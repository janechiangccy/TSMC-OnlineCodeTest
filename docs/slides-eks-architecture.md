---
marp: true
theme: default
paginate: true
size: 16:9
header: 'Online Code Test — 現行架構（EKS）與相對 k3s 的調整'
style: |
  section {
    font-family: -apple-system, "PingFang TC", "Microsoft JhengHei", sans-serif;
    font-size: 22px;
  }
  h1 { color: #1e40af; font-size: 38px; }
  h2 { color: #1e3a8a; }
  h3 { color: #1e3a8a; font-size: 26px; }
  table { font-size: 18px; }
  th { background: #1e40af; color: #fff; }
  td, th { padding: 4px 10px; }
  code { background: #f1f5f9; padding: 1px 6px; border-radius: 3px; font-size: 18px; }
  pre { background: #1e293b; color: #e2e8f0; font-size: 15px; border-radius: 6px; }
  .green { color: #16a34a; font-weight: bold; }
  .accent { color: #ea580c; font-weight: bold; }
  .muted { color: #64748b; }
  .big { font-size: 56px; font-weight: bold; color: #ea580c; }
  .quote {
    border-left: 4px solid #1e40af;
    padding-left: 16px;
    color: #475569;
    font-style: italic;
  }
  .pill {
    display: inline-block;
    background: #dbeafe;
    color: #1e40af;
    font-size: 15px;
    padding: 3px 12px;
    border-radius: 12px;
    font-weight: bold;
    margin: 4px 0;
  }
---

# Online Code Test
## 現行雲端架構（Phase 3 · EKS）與相對原本 k3s 的調整

<span class="pill">Amazon EKS</span> <span class="pill">RDS</span> <span class="pill">ElastiCache</span> <span class="pill">S3 / ECR</span> <span class="pill">Terraform</span> <span class="pill">HPA</span>

<span class="muted">一個雲原生課程的線上考試平台：FastAPI 後端 + 判題 worker + React SPA</span>

---

## 一句話總覽

<div class="quote">
從「一台 EC2 上的單節點 k3s、資料庫跑在叢集裡」，
演進成「<b>託管 EKS 多節點叢集</b> + <b>全託管資料層（RDS / ElastiCache / S3）</b>，
外加深淺健康檢查與 CPU 自動擴縮」。
</div>

**核心思路**：把「自己顧的有狀態元件」交給 AWS 託管，讓叢集內只留**無狀態工作負載**，好擴縮、好重建、好維運。

---

## 現行架構（Phase 3 · EKS）

```
🌐 Browser ──HTTPS──▶ Cloudflare Pages（靜態 SPA + Function）
                          │  反代 /api/*（HTTP）
                          ▼
                    AWS NLB（Service type=LoadBalancer）
                          │
   ┌──────────────────────┼───────  Amazon EKS (us-east-1)  ───────────────┐
   │  namespace: default  ▼                                                 │
   │     backend (FastAPI)  ── startup/liveness: /health  readiness: /readyz│
   │        │  HPA: CPU 50%，1→5 replicas                                    │
   │        │ enqueue                                                        │
   │  namespace: judge                                                       │
   │     judge-worker ──BLMOVE(pull)──▶ [Redis queue]                        │
   │        │ 建立 K8s Job（每份提交一個）                                    │
   │        ▼                                                                │
   │     sandbox Job  🔒 NetworkPolicy: deny-all ingress+egress             │
   └────────────────────────────────────────────────────────────────────────┘
        backend ─▶ RDS(PostgreSQL)   ─▶ ElastiCache(Redis)   ─▶ S3(原始碼)
        EKS node ─(node IAM role)─▶ ECR（映像）
```

<span class="muted">有狀態依賴全在叢集外（RDS / ElastiCache / S3）→ 叢集內沒有任何資料庫。</span>

---

## k3s → EKS：核心對照

| 面向 | 原本（k3s on EC2） | 現在（EKS） |
|---|---|---|
| 運算 | 單台 EC2 上**自建**單節點 k3s | **託管** control plane + 託管 node group（多 AZ、2 節點） |
| 資料庫 | 叢集內 Postgres **StatefulSet** | **Amazon RDS**（託管） |
| 佇列/快取 | 叢集內 **Redis** pod | **Amazon ElastiCache**（託管） |
| 備份 | `pg_dump` **CronJob** → S3 | **RDS 自動備份**（CronJob 已移除） |
| 對外入口 | **NodePort** + CF 反代到 EIP | **NLB**（`type: LoadBalancer`，CCM 自動開） |
| 供裝方式 | 手動 / 腳本 | **Terraform** IaC（`terraform/*.tf`） |
| 可靠性 | 基本 | **深淺 probes + HPA** 自動擴縮 |

---

## 調整 ① 運算層：自建單節點 → 託管多節點

**原本**：一台 EC2 自己裝 k3s → control plane 跟 workload 擠同一台，單點故障、要自己顧升級/etcd。

**現在**：Amazon EKS
- **control plane 託管**：AWS 顧 API server / etcd / 版本升級（$0.10/hr）
- **managed node group**：2× `t3.medium` 跨 AZ（1a / 1b），node 由 AWS 管理映像與 join
- node **IAM role 自帶 ECR 讀取權**：拉映像免 `imagePullSecret`

<span class="accent">好處</span>：高可用（多 AZ）、可水平加節點、重建叢集只要 `terraform apply`。

---

## 調整 ② 資料層：叢集內 → 全託管

**原本**：Postgres 用 StatefulSet + PVC、Redis 用一般 pod —— 資料的耐久性、備份、故障復原全要**自己顧**，且 pod 一漂移就有風險。

**現在**：
- **RDS (PostgreSQL)** — 託管、自動備份、故障自動復原
- **ElastiCache (Redis)** — 託管佇列/快取

<div class="quote">
把「有狀態」踢出叢集，叢集內只剩無狀態 pod →
擴縮、重建、升級都不再擔心「資料會不會跟著死」。
</div>

<span class="muted">代價：跨出叢集要顧網路（SG 放行 5432 / 6379）、且託管服務會持續計費。</span>

---

## 調整 ③ 對外入口：NodePort → NLB

**原本**：backend 用 **NodePort** 對外，前端 Cloudflare Pages Function 反代到 EC2 的 **EIP**。

**現在**：backend Service 改 **`type: LoadBalancer` + NLB annotation**
- EKS 內建 **CCM（Cloud Controller Manager）** 用叢集權限自動開一顆 **NLB**
- 自動標記 subnet、管理 node 的 NodePort，**免裝 Load Balancer Controller / IRSA**

<span class="muted">為何不用 Ingress/ALB？Learner Lab 禁建 IRSA、只有一個服務要對外 → NLB 最省事；第二個服務出現時才值得上 Ingress。</span>

---

## 調整 ④ 可靠性（新增）：深淺健康檢查

liveness 與 readiness **故意探測不同端點**，因為它們回答不同問題：

| Probe | 端點 | 檢查深度 | 依賴斷掉時 |
|---|---|---|---|
| startup / liveness | `/health` | **淺**：程序活著嗎 | 只在真正卡死才重啟 |
| readiness | `/readyz` | **深**：能服務真實請求嗎 | RDS 斷→**退出 endpoints、不重啟**，恢復後自動歸隊 |

<div class="quote">
若把 liveness 指向深檢查 → RDS 一次抖動就會「同時重啟所有 backend」，
把可恢復的小故障放大成自己造成的停機。
</div>

- **judge-worker** 無 HTTP port → 用 **exec liveness** 檢查心跳檔（每圈/每測資刷新，門檻 30s）；**不設 readiness**（拉模式自我節流、無入站流量）。

---

## 調整 ⑤ 可靠性（新增）：HPA 自動擴縮

`backend` 依 **CPU 使用率**自動水平擴縮：

- 目標 **50%**（相對 `requests.cpu`）、範圍 **1 → 5** replicas
- 擴得快（窗 0、+2/15s）、縮得慢（穩定窗 60s、-1/30s）
- Deployment **刻意不寫 `replicas`**：寫了會跟 HPA 打架（每次 `apply` 都重置）
- 前置：裝 **metrics-server** 提供 `metrics.k8s.io`

<span class="green">壓測驗證通過</span>：`/auth/login`（argon2 重 CPU）灌流量 → util 衝到 474% → 階梯擴 1→3→5；停壓後 60s 穩定窗再逐步縮回 1。

---

## 哪些「沒變」（k3s 時代就做好、直接沿用）

| 元件 | 說明 |
|---|---|
| **判題模型** | 每份提交開一個 **K8s Job**（Phase 1.5 就從 Docker-out-of-Docker 換掉） |
| **沙箱隔離** | `judge` namespace + **deny-all NetworkPolicy**（考生程式碼零網路）＋ RBAC 限定 SA |
| **原始碼儲存** | Amazon **S3**（presigned URL 存取） |
| **映像倉庫** | Amazon **ECR** ×5 |
| **前端** | Cloudflare Pages（靜態 SPA + Function 反代） |
| **CD** | GitHub Actions（push main 觸發） |

<span class="muted">EKS 上要補的是：把 NetworkPolicy 從 k3s 內建 enforce → 改用託管 vpc-cni addon 才會真正生效。</span>

---

## IaC 與可重現性

- **Terraform** 管 EKS cluster + node group + ECR + S3 + IAM（`terraform/*.tf`）
- 既有 ECR/S3 用 `terraform import` 納管，plan 收斂成「只 add EKS」
- **`scripts/eks-reattach.sh`**：叢集重建後一鍵回接 workload（kubeconfig → 放行 SG → secrets → vpc-cni netpol → apply → 印 NLB，全冪等）

<span class="accent">效果</span>：Learner Lab 每次停機後，`terraform apply` + 一支腳本即可把整套環境重建回來。

---

## Trade-offs（誠實揭露，都有退場路徑）

| 妥協 | 原因 | 下一步 |
|---|---|---|
| CD 仍部署到**已退役的 k3s** | EKS 是手動切、CD 未重接 | CI push ECR + `kubectl rollout` 打 EKS |
| `/api` 這段是 **明文 HTTP** | 無自訂網域 → 無 CF Named Tunnel | Ingress(ALB)+ACM 或 Named Tunnel |
| AWS 憑證存 **K8s Secret**、手動刷新 | Learner Lab 不給 IRSA | 每個 SA 用 **IRSA** 自簽短期憑證 |
| node group **固定大小** | Lab 限制並發實例數 | Cluster Autoscaler / Karpenter |
| 觀測 stack 只在 compose | 範圍先設在本機 | 上 `kube-prometheus-stack` |

---

## 未來規劃

- **worker HPA（KEDA）**：worker 是拉模式、CPU 是錯訊號 → 改依 **Redis 佇列長度**擴縮，並支援 **scale-to-zero**（沒題時收到 0 個 worker）
- **資料層擴縮**：評估 **Aurora**（Serverless v2 依負載自動調容量 / 讀取副本 autoscaling）
- **IRSA + OIDC**：拿掉長期憑證與靜態 SSH key
- **Ingress + TLS**：第二個對外服務出現時導入

---

## 小結

<div class="quote">
k3s → EKS 的本質不是「換一個 Kubernetes」，
而是<b>把有狀態與維運責任交給託管服務</b>，讓叢集專心跑無狀態工作負載。
</div>

- 運算：單節點自建 → **託管多節點 EKS**
- 資料：叢集內 StatefulSet/pod → **RDS / ElastiCache / S3**
- 入口：NodePort → **NLB**
- 可靠性：**深淺 probes + HPA 自動擴縮**（皆雲端驗證）
- 供裝：**Terraform + 一鍵回接腳本**

**判題安全模型（K8s Jobs + deny-all 沙箱）全程不變、直接沿用。**
