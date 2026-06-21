"""
K8sSpawner —— SandboxSpawner 的 Kubernetes Jobs 版實作。

worker 不自己開容器，改成請 k8s 開一個 Job：Job 內的 harness 逐筆跑使用者程式、
印 JSON 回來。取代 DooD（docker.sock），改用範圍受限的 ServiceAccount RBAC。

設計詳見 docs/judge-worker-k8s-jobs-design.md。
"""

import json
import time
import uuid

from kubernetes import client, config

from .base import CompletedRun, SandboxSpawner, SpawnerError

# Job 內 harness 的固定路徑與輸出協定（與 harness.py 對齊）
SANDBOX_MOUNT = "/sandbox"
HARNESS_CMD = ["python3", "/sandbox/harness.py"]

POD_MEM_CEILING = "1Gi"      # pod 天花板（host 保護）；題目 memory 由 harness rlimit 套在「使用者程式」上
POD_CPU = "1"                # 固定 1 核；時間維度靠 timeout / activeDeadlineSeconds
TMP_SIZE = "128Mi"           # /tmp emptyDir 上限（cpp a.out + 每筆 work dir）
TTL_SEC = 120                # 跑完 120s 自動清 Job（留窗口 debug）
DEADLINE_BUFFER_SEC = 30     # activeDeadlineSeconds 的緩衝（容器啟動 + 編譯）
POLL_INTERVAL_SEC = 1
IMAGE_PULL_SECRET = "ecr-secret"   # 判題 pod 拉私有 ECR sandbox image 用（judge ns 內）
SANDBOX_UID = 65532                 # sandbox image 的 nonroot uid（python distroless / cpp 都是 65532）
LOG_READ_RETRIES = 10               # pod log 收集有延遲，空 log 重試
LOG_READ_BACKOFF_SEC = 1


class K8sSpawner(SandboxSpawner):
    batch_preferred = True  # pod 排程貴 → 整批跑一個 Job（run_official 會走 run_batch）

    def __init__(self, namespace: str = "judge"):
        # in-cluster：worker pod 用掛進來的 ServiceAccount token 認證。
        config.load_incluster_config()
        self.namespace = namespace
        self.batch = client.BatchV1Api()
        self.core = client.CoreV1Api()

    # run() 單筆 = run_batch 一筆，保持介面相容（無 per-problem memory）。
    def run(self, image, source, source_filename, stdin, timeout) -> CompletedRun:
        return self.run_batch(image, source, source_filename, [stdin], timeout)[0]

    def run_batch(self, image, source, source_filename, cases, timeout, memory_limit_mb=None) -> list[CompletedRun]:
        name = f"sandbox-{uuid.uuid4().hex[:12]}"
        try:
            self._create_configmap(name, source, source_filename, cases)
            manifest = self._build_job_manifest(
                name, image, source_filename, len(cases), timeout, memory_limit_mb
            )
            self.batch.create_namespaced_job(self.namespace, manifest)

            self._wait_for_completion(name, deadline_sec=timeout * len(cases) + DEADLINE_BUFFER_SEC)

            logs = self._read_pod_logs(name)
            return self._parse_logs(logs, expected=len(cases))
        except SpawnerError:
            raise
        except client.ApiException as e:
            # k8s API 層級壞掉（RBAC 不足、API 不通）= 平台異常，不是判題結果。
            raise SpawnerError(f"k8s API error: {e.status} {e.reason}") from e
        finally:
            self._cleanup(name)

    # ── ConfigMap：把 source + 所有 input + harness 打包，掛進 Job ────────────
    # 已知限制：ConfigMap 總大小上限 ~1 MiB（etcd）。測資很大時要改走 volume/S3，v1 先不處理。
    def _create_configmap(self, name, source, source_filename, cases):
        data = {
            source_filename: source,
            "harness.py": _load_harness_src(),
        }
        for i, stdin in enumerate(cases):
            data[f"input_{i}.txt"] = stdin
        body = client.V1ConfigMap(
            metadata=client.V1ObjectMeta(name=name),
            data=data,
        )
        self.core.create_namespaced_config_map(self.namespace, body)

    # ── Job/pod spec（對齊 DockerSpawner 的加固）─────────────────────────────
    def _build_job_manifest(self, name, image, source_filename, num_cases, timeout, memory_limit_mb) -> client.V1Job:
        container = client.V1Container(
            name="sandbox",
            image=image,
            command=HARNESS_CMD,
            env=[
                client.V1EnvVar("SOURCE_FILENAME", source_filename),
                client.V1EnvVar("CASE_TIMEOUT", str(int(timeout))),  # harness int() 解析，需整數字串
                client.V1EnvVar("NUM_CASES", str(num_cases)),
                client.V1EnvVar("MEMORY_LIMIT_MB", str(memory_limit_mb or 0)),
                client.V1EnvVar("PYTHONDONTWRITEBYTECODE", "1"),  # /sandbox 是 :ro，別讓 py 寫 .pyc 噴錯
            ],
            security_context=client.V1SecurityContext(
                run_as_non_root=True,
                run_as_user=SANDBOX_UID,  # image USER 是名字 "nonroot"，k8s 要數字 UID 才能驗 non-root
                allow_privilege_escalation=False,
                read_only_root_filesystem=True,
                capabilities=client.V1Capabilities(drop=["ALL"]),
            ),
            resources=client.V1ResourceRequirements(
                limits={"memory": POD_MEM_CEILING, "cpu": POD_CPU},
            ),
            volume_mounts=[
                client.V1VolumeMount(name="sandbox", mount_path=SANDBOX_MOUNT, read_only=True),
                client.V1VolumeMount(name="tmp", mount_path="/tmp"),
            ],
        )
        pod_spec = client.V1PodSpec(
            restart_policy="Never",
            automount_service_account_token=False,  # 判題 pod 不需要 k8s token
            image_pull_secrets=[client.V1LocalObjectReference(name=IMAGE_PULL_SECRET)],
            containers=[container],
            volumes=[
                client.V1Volume(
                    name="sandbox",
                    config_map=client.V1ConfigMapVolumeSource(name=name),
                ),
                client.V1Volume(
                    name="tmp",
                    empty_dir=client.V1EmptyDirVolumeSource(medium="Memory", size_limit=TMP_SIZE),
                ),
            ],
        )
        template = client.V1PodTemplateSpec(
            metadata=client.V1ObjectMeta(labels={"app": "sandbox"}),  # 供 NetworkPolicy default-deny egress 選中
            spec=pod_spec,
        )
        # known gap：pids-limit（fork bomb 防護）pod spec 沒有欄位，靠節點 kubelet 的 podPidsLimit 預設；
        # 程式裡先不處理，之後在 k3s 設 kubelet podPidsLimit。
        return client.V1Job(
            metadata=client.V1ObjectMeta(name=name),
            spec=client.V1JobSpec(
                backoff_limit=0,
                ttl_seconds_after_finished=TTL_SEC,
                # k8s API 要 int64：timeout 是 float（time_limit_ms/1000 + margin），需取整
                active_deadline_seconds=int(timeout * num_cases + DEADLINE_BUFFER_SEC),
                template=template,
            ),
        )

    # ── 等 Job 完成 / 失敗 / 逾時（poll）────────────────────────────────────
    def _wait_for_completion(self, name, deadline_sec):
        waited = 0
        # 多等一點：deadline 是 Job 自己的 activeDeadlineSeconds，我們在外面要等它真的被標 failed。
        while waited <= deadline_sec + 15:
            status = self.batch.read_namespaced_job_status(name, self.namespace).status
            if status.succeeded:
                return
            if status.failed:
                # 可能是 user code 非零、也可能 activeDeadlineSeconds 砍掉（job-level）。
                # 無論哪種，harness 已逐筆 flush JSON；交給 _parse_logs 用「筆數對不對」判斷是否完整。
                return
            time.sleep(POLL_INTERVAL_SEC)
            waited += POLL_INTERVAL_SEC
        # 平台卡死（pod 一直 Pending / ImagePullBackOff）→ 視為平台異常。
        raise SpawnerError(f"job {name} 等超過 {deadline_sec + 15}s 仍未結束（可能 pod 卡 Pending/ImagePull）")

    # ── 讀 pod log ───────────────────────────────────────────────────────────
    # Job succeeded 後，pod log 不一定立刻可讀（distroless pod 結束很快，log 收集有延遲）。
    # 空 log 時重試幾次，避免 race 造成「回傳 0 筆」誤判。
    def _read_pod_logs(self, job_name) -> str:
        pods = self.core.list_namespaced_pod(
            self.namespace, label_selector=f"job-name={job_name}"
        )
        if not pods.items:
            raise SpawnerError(f"no pod found for job {job_name}")
        pod_name = pods.items[0].metadata.name
        last_err = None
        for attempt in range(LOG_READ_RETRIES):
            try:
                # _preload_content=False：拿原始 bytes，自己 decode。
                # 預設 True 時，client 會把「剛好是合法 JSON 的 log」自動反序列化成 dict，
                # 再 str() 化成單引號 repr → json.loads 解不了（k8s python client 的陷阱）。
                resp = self.core.read_namespaced_pod_log(
                    pod_name, self.namespace, _preload_content=False
                )
                logs = resp.data.decode("utf-8", errors="replace")
                if logs.strip():
                    return logs
                last_err = f"empty (attempt {attempt})"
            except client.ApiException as e:
                last_err = f"ApiException {e.status} (attempt {attempt})"
            time.sleep(LOG_READ_BACKOFF_SEC)
        print(f"[k8s_spawner] WARN read log pod={pod_name} 最終空: {last_err}", flush=True)
        return ""  # 真的空 → 交給 _parse_logs 用「筆數不符」報錯

    # ── 解析 harness 印的 JSON lines → list[CompletedRun] ─────────────────────
    def _parse_logs(self, logs: str, expected: int) -> list[CompletedRun]:
        results: list[CompletedRun] = []
        for line in logs.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue  # 略過非 JSON 雜訊（保險）
            results.append(
                CompletedRun(
                    stdout=d.get("stdout", ""),
                    stderr=d.get("stderr", ""),
                    exit_code=d.get("exit", -1),
                    duration_sec=d.get("dur", 0.0),
                    timed_out=d.get("timed_out", False),
                )
            )
        if len(results) != expected:
            raise SpawnerError(
                f"harness 回傳 {len(results)} 筆、預期 {expected} 筆（pod 可能中途被砍/OOM）"
            )
        return results

    # ── 清理；ConfigMap 也一併刪 ──────────────────────────────────────────────
    def _cleanup(self, name):
        opts = client.V1DeleteOptions(propagation_policy="Background")
        for delete in (
            lambda: self.batch.delete_namespaced_job(name, self.namespace, body=opts),
            lambda: self.core.delete_namespaced_config_map(name, self.namespace),
        ):
            try:
                delete()
            except client.ApiException:
                pass  # 已被 ttl / 連帶清掉就算了


def _load_harness_src() -> str:
    """讀同 repo 的 harness.py 原始碼，塞進 ConfigMap。"""
    from pathlib import Path

    return (Path(__file__).parent.parent / "harness.py").read_text()
