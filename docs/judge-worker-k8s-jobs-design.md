# judge-worker：DooD → K8s Jobs 設計筆記

## 目標
讓判題在 k3s/EKS 上跑（不依賴 docker.sock、不需特權）。worker 不自己開容器，改成**請 k8s 開 Job**。

## 切入點
新增 **`spawner/k8s_spawner.py`**，用 env `SANDBOX_RUNTIME=docker|k8s` 做 factory 選擇。
注意：因為選「一提交一 Job」（決策 ②），spawner 介面要從 per-testcase 的 `run()` 擴成
per-submission 的 `run_batch()`，**worker 原本的 per-testcase 迴圈下沉到 Job 內的 harness**
（不是純零改動 drop-in；docker 版也順帶實作 `run_batch` 保持兩邊一致）。

## Docker → K8s Job 對應
| DockerSpawner | K8sSpawner |
|---|---|
| `docker run --rm --name <uuid>` | `Job` `sandbox-<uuid>`，`restartPolicy: Never`、`backoffLimit: 0` |
| source `-v host_dir:/sandbox:ro` | **ConfigMap**（裝 source + input）掛 `/sandbox:ro` |
| testcase input 走 stdin | input 當檔案 `/sandbox/input.txt`，pod `command` 改成 `程式 < /sandbox/input.txt`（**不改 sandbox image**） |
| `--network=none` | **NetworkPolicy** default-deny egress（k3s 內建支援） |
| `--memory/--cpus/--pids` | pod `resources.limits` |
| `--cap-drop=ALL/no-new-priv/--read-only` | `securityContext`：drop ALL、`allowPrivilegeEscalation:false`、`readOnlyRootFilesystem:true`、`runAsNonRoot:true` |
| `--tmpfs /tmp` | `emptyDir{medium: Memory}` 掛 `/tmp` |
| timeout → `docker kill` | Job `activeDeadlineSeconds`（逾時 k8s 自動殺） |
| 抓 stdout/exit | `read_namespaced_pod_log` + pod status `exitCode`；逾時看 Job `DeadlineExceeded` |
| `--rm` 清理 | `ttlSecondsAfterFinished`（跑完自動清）+ ConfigMap 設 ownerReference 跟著清 |

## 三個關鍵決策（已選）
1. **input 怎麼餵** → 檔案化（ConfigMap 放 `input.txt`，pod command 重導 `< input.txt`）。乾淨、可重現、**不用改 sandbox image**。
2. **一次提交開幾個 Job** → **一提交一個 Job**，Job 內用 **harness** 跑完全部測資。好處：1 次 pod 排程 vs 50 次，延遲大幅下降。代價：(a) 介面改 `run_batch`、worker 迴圈下沉；(b) 測資共用同一 pod，隔離較弱 → harness 每筆開**全新 subprocess** + 清 `/tmp` + 每筆 `timeout` 緩解。
3. **網路隔離** → NetworkPolicy default-deny（sandbox pod 貼專屬 label，policy 擋所有 egress）。

## RBAC（worker 的 ServiceAccount）
專屬 namespace（如 `judge`）內的 Role：
- `jobs`：create / get / list / delete
- `pods`、`pods/log`：get / list
- `configmaps`：create / delete

## harness（放進 Job 跑的跑腿腳本）
mount 進 pod（ConfigMap 或烤進 sandbox image）。職責：
- 讀 `/sandbox/source.*` 與 `/sandbox/inputs/<i>.txt`（所有測資）
- 逐筆：`timeout <sec> 程式 < inputs/<i>.txt`，每筆**全新 subprocess** + 跑前清 `/tmp`
- 每筆印一行 **JSON**：`{"i":i,"exit":code,"stdout":"...","dur":sec,"timed_out":bool}`
worker 端讀 pod log、逐行 parse → 一筆筆 `CompletedRun` 餵原本的 verdict 邏輯。

## `run_batch()` 流程
1. `name = sandbox-<uuid>`
2. 建 ConfigMap（source + 所有 `inputs/<i>.txt` + harness）
3. 建 Job（掛 ConfigMap、emptyDir /tmp、securityContext、resources、
   `activeDeadlineSeconds=Σ每筆timeout+緩衝`、`ttlSecondsAfterFinished`、`automountServiceAccountToken:false`）
4. watch Job 直到 Complete / Failed / DeadlineExceeded
5. 讀 pod log → 逐行 parse JSON → list[CompletedRun]
6. 刪 Job（ConfigMap 靠 ownerReference 連帶清）
7. 回 list[CompletedRun]

## 已知 wrinkle（要在程式裡處理）
- **stdout/stderr 分離**：因為 harness 自己抓每筆的 stdout/stderr（不靠 pod log 合流），這點反而被 harness 解掉——harness 用 subprocess `capture_output` 分開收，塞進 JSON。pod log 只用來「傳 JSON 回 worker」。
- **跨測資隔離**：共用 pod → harness 每筆全新 subprocess + 清 `/tmp` + `timeout`（見上）。
- **harness 自身要安全**：它跟使用者程式同 pod、但要避免被污染（harness 用絕對路徑、不信任 user 留下的檔）。
- **k3s NetworkPolicy**：確認內建 CNI 有 enforce（k3s 預設支援）。

## 交付物
- `judge-worker/spawner/base.py`：介面加 `run_batch()`
- `judge-worker/spawner/k8s_spawner.py`：實作 `run_batch()`
- `judge-worker/spawner/docker_spawner.py`：也補 `run_batch()`（兩邊一致）
- `judge-worker/harness.py`（或 sh）：Job 內逐筆跑 + 印 JSON
- `judge-worker/requirements.txt` 加 `kubernetes`
- `worker.py`：per-testcase 迴圈改呼叫 `run_batch`
- `k8s/judge-rbac.yaml`（ServiceAccount + Role + RoleBinding）
- `k8s/judge-networkpolicy.yaml`（default-deny egress）
