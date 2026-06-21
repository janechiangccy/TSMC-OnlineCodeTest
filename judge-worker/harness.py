"""
harness.py —— 跑在 K8s Job 的 pod 內，逐筆跑使用者程式、印 JSON 回 worker。

被 K8sSpawner 透過 ConfigMap 掛到 /sandbox/harness.py，當 container command 執行。
輸出協定：每筆測資印「一行 JSON」到 stdout，worker 端 _parse_logs 逐行解析：
    {"i": 0, "exit": 0, "stdout": "...", "stderr": "...", "dur": 0.01, "timed_out": false}

決策（見 docs/judge-worker-k8s-jobs-design.md）：
- cpp 只編譯一次（迴圈前），編譯失敗 → 整批 CE（exit 100）
- 每筆：全新 process group（setsid）+ 題目 memory 用 RLIMIT_AS 套在使用者程式上
- 逾時 → 殺整個 process group（防 fork 的孫程序殘留）
- 跨測資隔離：每筆跑前清空 work dir（保留已編譯的 /tmp/a.out）
- stdout/stderr 各截斷至 1 MiB
"""

import json
import os
import resource
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

SANDBOX = Path("/sandbox")
WORK_DIR = "/tmp/work"        # 使用者程式的 cwd；每筆重置（不動 /tmp/a.out）
CPP_BINARY = "/tmp/a.out"
CE_EXIT = 100                 # 沿用現有 cpp entrypoint 慣例：compile error = exit 100
MAX_OUTPUT = 1024 * 1024      # 每條串流上限 1 MiB


class CompileError(Exception):
    """編譯失敗（cpp）/ 不支援的語言 → main 把整批標 CE。"""


def build_run_argv(source_path: Path) -> list[str]:
    """語言 → 啟動 argv。cpp 在這裡編一次（迴圈前），失敗 raise CompileError。"""
    suffix = source_path.suffix
    if suffix == ".py":
        return ["python3", str(source_path)]
    if suffix == ".cpp":
        proc = subprocess.run(
            ["g++", "-O2", "-std=c++17", "-pipe", "-o", CPP_BINARY, str(source_path)],
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            raise CompileError(proc.stderr)
        return [CPP_BINARY]
    raise CompileError(f"unsupported language: {suffix}")


def run_one_case(argv: list[str], stdin_text: str, timeout: int, mem_limit_mb: int) -> dict:
    """跑一筆測資，回傳對齊輸出協定的 dict。"""
    _reset_work_dir()
    start = time.monotonic()
    proc = subprocess.Popen(
        argv,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        cwd=WORK_DIR,
        preexec_fn=_child_setup(mem_limit_mb),
    )
    try:
        out, err = proc.communicate(input=stdin_text, timeout=timeout)
        exit_code, timed_out = proc.returncode, False
    except subprocess.TimeoutExpired:
        _kill_group(proc.pid)                      # 殺整個 process group
        out, err = proc.communicate()              # 收尾、避免殭屍
        exit_code, timed_out = -1, True
    return {
        "exit": exit_code,
        "stdout": _truncate(out or ""),
        "stderr": _truncate(err or ""),
        "dur": round(time.monotonic() - start, 4),
        "timed_out": timed_out,
    }


def _child_setup(mem_limit_mb: int):
    """在 fork 後、exec 前於子程序執行：開新 session（process group）+ 套記憶體上限。"""
    def fn():
        os.setsid()  # 自成一個 process group → 逾時時可一次殺整群
        if mem_limit_mb and mem_limit_mb > 0:
            limit = mem_limit_mb * 1024 * 1024
            # RLIMIT_AS：限制「使用者程式」的虛擬位址空間 → 超過 → 該筆被 kill → MLE
            resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    return fn


def _kill_group(pid: int) -> None:
    try:
        os.killpg(os.getpgid(pid), signal.SIGKILL)
    except ProcessLookupError:
        pass  # 已自然結束


def _reset_work_dir() -> None:
    shutil.rmtree(WORK_DIR, ignore_errors=True)
    os.makedirs(WORK_DIR, exist_ok=True)


def _truncate(s: str) -> str:
    # 已知限制：communicate() 會先把整段讀進記憶體才截斷；真正狂印 GB 的程式靠
    # pod memory ceiling + RLIMIT_AS 當 backstop（會先 OOM/被殺）。v1 接受此限制。
    if len(s) > MAX_OUTPUT:
        return s[:MAX_OUTPUT] + "\n...[truncated]"
    return s


def main() -> int:
    source_filename = os.environ["SOURCE_FILENAME"]
    timeout = int(float(os.environ["CASE_TIMEOUT"]))  # 容錯：可能傳進 "4" 或 "4.0"
    num_cases = int(os.environ["NUM_CASES"])
    mem_limit_mb = int(os.environ.get("MEMORY_LIMIT_MB", "0"))

    try:
        argv = build_run_argv(SANDBOX / source_filename)
    except CompileError as e:
        # 編譯失敗 → 整批每筆標 CE（exit 100）
        for i in range(num_cases):
            _emit({"i": i, "exit": CE_EXIT, "stdout": "",
                   "stderr": _truncate(str(e)), "dur": 0.0, "timed_out": False})
        return 0

    for i in range(num_cases):
        stdin_text = (SANDBOX / f"input_{i}.txt").read_text()
        result = run_one_case(argv, stdin_text, timeout, mem_limit_mb)
        result["i"] = i
        _emit(result)
    return 0


def _emit(d: dict) -> None:
    # 一行一筆 JSON；flush 確保即時可讀（worker 逐行 parse）。
    print(json.dumps(d), flush=True)


if __name__ == "__main__":
    sys.exit(main())
