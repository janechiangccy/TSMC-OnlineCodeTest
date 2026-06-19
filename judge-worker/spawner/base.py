"""
SandboxSpawner 介面層。

worker 主流程只跟這個檔案的 ABC 對話，永遠不知道下面是 docker / k8s / firecracker。
新增執行平台 = 新寫一個 SandboxSpawner 子類，worker 主流程零改動。
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass


class SpawnerError(Exception):
    """執行平台層級異常：docker daemon 死、k8s API 不通、image pull 失敗等。

    跟 CompletedRun.exit_code != 0 不同：那是 user code 跑出非零、屬於判題結果；
    SpawnerError 是平台本身壞掉、worker 應該 log + ACK + 不 retry（合約 4 #1）。

    Step 8 worker.consume_once 會 catch、ACK 訊息丟掉、靠監控 alert。
    """


@dataclass(frozen=True)
class CompletedRun:
    """sandbox 執行完一次的「結果資料」——不含任何資源控制物件。

    每個欄位都是 raw signal、跟 verdict 邏輯無關；
    verdict 由 worker 根據這些欄位 + submission expected_output 判定。

    刻意不放的欄位：
    - container_id / pod_name 這類「實作層 ID」——藏在 spawner 內部，
      避免 worker 感知到下面是 docker 還是 k8s。
    - peak_memory_mb——Step 7 加 memory limit 時再加，現在沒用上。
    """

    stdout: str
    stderr: str
    exit_code: int
    duration_sec: float
    timed_out: bool


class SandboxSpawner(ABC):
    """執行平台的抽象介面。

    合約：
      - 阻塞，直到「跑完 / TLE / 容器死」其中一個發生
      - 一次性回 CompletedRun（資料），不回 container 控制物件
      - 內部要負責清理（避免 orphan container / orphan k8s Job）
      - timeout 視為「預期內結果」（CompletedRun.timed_out=True），不 raise
      - 平台真的壞掉（daemon 死、API 不通）才 raise——這是異常事件
    """

    # 能力旗標：run_official 用它決定走「整批一次（run_batch）」還是「逐筆 run() + 執行層 fail-fast」。
    # docker（False）：逐筆便宜，保留 fail-fast；k8s（True）：pod 排程貴，整批一次省排程。
    # 用旗標而非 isinstance，worker 不需感知背後是哪個平台。
    batch_preferred: bool = False

    @abstractmethod
    def run(
        self,
        image: str,
        source: str,
        source_filename: str,
        stdin: str,
        timeout: int,
    ) -> CompletedRun:
        """跑一次 sandbox。

        Args:
            image: sandbox image 名稱（例：'sandbox:python', 'sandbox:cpp'）
            source: user 提交的 source code；spawner 負責放到容器的固定路徑 /sandbox/<filename>
            source_filename: 容器內 source 檔名（例：'source.py', 'source.cpp'）
            stdin: 餵程式 process 的 stdin —— 即 testcase input_data
            timeout: 執行時間上限（秒）；超過視為 TLE

        Returns:
            CompletedRun，含 stdout / stderr / exit_code / duration_sec / timed_out

        Note:
            Step 6 → Step 8 protocol 變動：source code 與 testcase input 分離。
            舊版 `stdin=source_code` 走 ENTRYPOINT ["python3", "-"]、testcase input 無路可走；
            新版 source 走 /sandbox readonly mount、stdin 純粹是 process stdin。
        """
        ...

    def run_batch(
        self,
        image: str,
        source: str,
        source_filename: str,
        cases: list[str],
        timeout: int,
        memory_limit_mb: int | None = None,
    ) -> list[CompletedRun]:
        """跑「一次提交」的整批 testcase。

        Args:
            cases: 每個元素是一筆 testcase 的 stdin（input_data）；順序 == 回傳順序。
            timeout: 每一筆的執行上限（秒），逐筆套用（不是整批）。
            memory_limit_mb: 題目記憶體上限（MB），對「使用者程式」單獨套用。
                K8sSpawner 在 harness 內用 rlimit 套（超過→該筆 MLE）。
                None → 不額外套。DockerSpawner 沿用固定天花板、忽略此值（維持現有行為）。

        Returns:
            list[CompletedRun]，長度與順序對齊 cases。

        預設實作：逐筆呼叫 run()。DockerSpawner 直接沿用即可（docker run 本來就快）。
        K8sSpawner override 成「一個 Job 內用 harness 跑完整批」，把 50 次 pod 排程降為 1 次。
        """
        return [
            self.run(image, source, source_filename, stdin, timeout)
            for stdin in cases
        ]
