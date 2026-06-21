"""SandboxSpawner factory：依環境變數 SANDBOX_RUNTIME 選執行平台。

worker 主流程只呼叫 make_spawner()，拿到一個 SandboxSpawner（介面），
完全不知道背後是 docker 還是 k8s。切換 runtime = 只改一個環境變數。

  SANDBOX_RUNTIME=docker（預設）→ DockerSpawner（本機開發 / docker-compose）
  SANDBOX_RUNTIME=k8s            → K8sSpawner（上雲 / k3s、EKS）

lazy import：選 docker 時不需要裝 kubernetes 套件，反之亦然。
"""

import os

from .base import CompletedRun, SandboxSpawner, SpawnerError  # noqa: F401 (re-export)


def make_spawner() -> SandboxSpawner:
    runtime = os.environ.get("SANDBOX_RUNTIME", "docker").lower()
    if runtime == "docker":
        from .docker_spawner import DockerSpawner

        return DockerSpawner()
    if runtime == "k8s":
        from .k8s_spawner import K8sSpawner

        return K8sSpawner(namespace=os.environ.get("JUDGE_NAMESPACE", "judge"))
    raise ValueError(f"未知的 SANDBOX_RUNTIME={runtime!r}（可用：docker / k8s）")
