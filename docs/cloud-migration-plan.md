# Cloud Migration Plan

> **目的**：把這個地端 docker-compose 專案部署到 AWS，作為求職 portfolio。
> **策略**：兩階段 —— Phase 1 用 k3s on EC2 做完整可 demo 版（兩天）、Phase 2 遷移到 EKS（後續半天到一天）。
> **學習目標**：自己動手寫、自己 debug、能在面試講出「為什麼」。AI 只解釋概念、不代寫關鍵 IaC / manifest。
> **本文件**：規劃用，不是教學文。實作筆記另開 `docs/cloud-migration-notes.md`。

---

## 1. 為什麼選兩階段（k3s → EKS）而不是直接 EKS

**直接 EKS 兩天衝的風險**：
- Day 1 ALB Ingress 503 牆機率高（IRSA OIDC + target group health check 雙重新手坑）
- AWS Academy Lab 不一定支援 EKS（不到開工不知道）
- EKS provision 15-20 min × 多次 apply、燒掉大量「等待時間」
- 最壞情況：兩天結束 backend 還沒上線

**k3s → EKS 兩階段的優勢**：
- 兩天結束**保證有完整可 demo 的東西**（k3s 版上線）
- k3s 學 K8s 純度高（不被 managed service 隱藏細節）
- 同一份 manifest 90% 可重用、Phase 2 純加 cloud-managed 那層
- 履歷故事 = 「先 k3s 驗 manifest、再 EKS 上 prod」，業界真實流程
- HackMD 寫得出兩篇技術文章（k3s 踩坑 + k3s→EKS 遷移踩坑）

**前提**：
- 兩個禮拜內還有額外 4-6h 投入 Phase 2（**現在就 calendar 卡死具體 Saturday，不是「兩週內」**）
- 接受短期履歷可能只有 k3s portfolio
- 接受 Phase 1 demo 不是「真正的 cloud-managed K8s」
- **Phase 1 必須當 standalone resume-ready 交付**，不能假設 Phase 2 一定會做

**避免 k3s-isms 污染 manifest**：
- 不用 Traefik 專屬 CRD（`IngressRoute`），用 standard `Ingress` resource
- 不依賴 `local-path` 特性、StorageClass 名稱抽出來
- Postgres 連線用 Secret 注入、不寫死 service name
- 目的：Phase 2 改動最小

---

## 2. 範圍與決策

### Phase 1 上雲服務（k3s on EC2）

| 元件 | 選擇 |
|---|---|
| Cluster | k3s 1.30+ 單 node 在 EC2（t3.large，4 vCPU / 8 GB / 30 GB gp3） |
| DB | Postgres StatefulSet in-cluster，PVC 用 k3s 內建 `local-path` |
| Redis | Deployment in-cluster，emptyDir |
| Object Storage | **AWS S3**（不在 k3s 內，學雲端 SDK 整合） |
| Image registry | **AWS ECR** private repo × 3（backend、judge-worker、email-worker） |
| Ingress | k3s 內建 Traefik，但用 standard `Ingress` resource（不用 `IngressRoute` CRD） |
| Frontend | **Cloudflare Pages**（free、auto HTTPS、CDN） |
| Backend TLS | **Cloudflare Quick Tunnel**（cloudflared 跑成 Deployment、`--url http://backend:8000`、CF 派發 `*.trycloudflare.com`、free HTTPS、**ephemeral** — 重啟換 URL） |
| Domain | 不買，用 `*.pages.dev`（frontend）+ `*.trycloudflare.com`（backend Quick Tunnel） |

### Phase 2 遷移到 EKS（未來 4-6h，下面第 5 節有 8-10h 真實估算）

| 改動 | 動作 |
|---|---|
| Cluster | Terraform `terraform-aws-modules/eks/aws`，2× t3.medium worker |
| Storage | k3s `local-path` → EBS CSI driver + `gp3` StorageClass |
| DB | StatefulSet 改用 EBS PV（保留 in-cluster），**不**搬 RDS |
| Ingress | Traefik → AWS Load Balancer Controller + ALB Ingress |
| IAM | EC2 instance role → **暫時繼續用 EKS node group role**（IRSA 移到 Phase 2.5） |
| TLS | 仍走 CF Tunnel（不裝 cert-manager + ACM、不買 domain） |
| Image pull | imagePullSecret 拿掉，改 node IAM role |
| CI/CD | SSH `kubectl apply` → GH Actions + **static AWS key in GH Secret**（OIDC 移到 Phase 2.5） |

### Phase 2.5（之後的 blog 題材，每段 1-2h）

- GH Actions Static AWS Key → OIDC（blog #3）
- EKS node role → IRSA per-SA（blog #4）
- 「我用 90 min 開了 RDS 並接 backend」一次性驗證（blog #5）
- NetworkPolicy + L4 segmentation（blog #6）
- 把 Day 1+2 真實 incident log 擴成完整 postmortem（blog #7）

### 故意跳過（README 註明）
- cert-manager + ACM TLS、自訂 domain（用 CF Tunnel 取代）
- kube-prometheus-stack 上雲（地端已有，雲端重裝零學習）
- ArgoCD / GitOps（超出 junior 範圍）
- HPA / Cluster Autoscaler、multi-AZ / HA
- RDS、ElastiCache、SQS、Lambda、Fargate

### 不能跳過
- K8s Secret 管 DB / JWT / WORKER_SECRET（**絕對不烤進 image**）
- Liveness / Readiness / Startup probes
- Resource requests / limits（每個 container 都要設、**Day 1 跑 10 min 流量後用 `kubectl top` 調校**）
- judge-worker DooD → K8s Jobs 重寫（**Phase 1 最重要差異化 artifact、雲端無關**）
- Networking 基礎理解（CIDR / DNS / NAT / L4 vs L7）

---

## 3. 開工前家庭作業（15-30 min，Day 1 開工前一晚做）

**這段做完才能保 Day 1 不撞牆**：

- [ ] **Cloudflare 帳號註冊好**（free tier）→ 之後 frontend 上 CF Pages 會用到。**Quick Tunnel 不用預建 named tunnel**（cloudflared CLI 直接跑、CF 隨機派 URL）。
- [ ] **預讀 ECR 認證指令**：
  ```bash
  aws ecr get-login-password --region <region> | \
    kubectl create secret docker-registry ecr-secret \
    --docker-server=<account>.dkr.ecr.<region>.amazonaws.com \
    --docker-username=AWS \
    --docker-password-stdin
  ```
  ECR token 12h 過期、之後要 CronJob 重刷。預讀避免 Day 1 卡 20 min 在 `ImagePullBackOff: 401`。
- [ ] **Academy Lab 環境驗證**：`aws sts get-caller-identity`、`aws ec2 describe-instance-types --instance-types t3.large`、`aws ecr describe-repositories`、`aws s3 mb s3://test-octest-$(date +%s)` 後 `rb`
- [ ] **本地工具裝好**：`terraform`、`kubectl`、`aws cli` v2、`cloudflared`
- [ ] **Repo 切回 `main` + `git pull`**（local 落後 84 commit）

---

## 4. Phase 1 課表（兩個整天）

### Day 1（8h）—— Cluster + Backend 上線（k3s）

| 時段 | 主題 | 重點 |
|---|---|---|
| 0:00–0:30 | EC2 開機 | t3.large、SG 開 22/443、SSH key、Elastic IP（避免 stop/start 換 IP） |
| 0:30–1:00 | k3s install | `curl -sfL https://get.k3s.io \| sh -`，30 秒裝完。`kubectl get nodes` 驗 |
| 1:00–1:30 | 遠端 kubectl | 拉 `/etc/rancher/k3s/k3s.yaml`、改 server IP、設 `KUBECONFIG` |
| 1:30–2:00 | ECR 連通 | 用昨晚預讀的指令、push backend image、建 imagePullSecret |
| 2:00–3:30 | Backend Deployment + Service + Secret | 手寫 YAML，probes + resources 都加上 |
| 3:30–4:30 | Postgres StatefulSet + PVC | local-path StorageClass、跑 init script |
| 4:30–5:30 | Cloudflare Quick Tunnel | cloudflared Deployment 跑 `cloudflared tunnel --url http://backend:8000`、從 pod log 撈 `*.trycloudflare.com` URL、外網用 HTTPS 打到 backend |
| 5:30–6:00 | `kubectl top` + Resource 調校 | 跑 10 min 流量、根據真實使用調 requests/limits |
| 6:00–6:30 | Troubleshooting drill | 30 min 限定：故意改錯 image tag、用 `describe`/`logs`/`events` debug。**Day 1 一整天真實 debug 已經做了**，這段壓縮 |
| 6:30–8:00 | Terraform 化 | 1.5h：EC2 + SG + EIP + ECR + S3 + IAM instance role；k3s 用 `user_data` 啟動腳本裝 |

**Day 1 結束 evening 任務（30 min 紙上設計、不要寫 code）**：
- Day 2 的 DooD → K8s Jobs spawner 預先決定：
  - **code 怎麼進 Job pod**？（ConfigMap mount / emptyDir + initContainer / PVC？）
  - **結果怎麼回收**？（poll `job.status.succeeded` / watch / sidecar log streamer？）
  - **cleanup**：`ttlSecondsAfterFinished=300` vs 手動 delete？
  - **RBAC**：worker SA 要哪些 verb on `jobs.batch`？
- 這 30 min 紙上設計做了、Day 2 的 4h 才會夠

### Day 2（8h）—— Differentiator + CI/CD

| 時段 | 主題 | 重點 |
|---|---|---|
| 0:00–4:00 | **judge-worker DooD → K8s Jobs spawner 重寫** | `kubernetes` Python client、`create_namespaced_job`、resource limits + `ttlSecondsAfterFinished` + log fetch、ServiceAccount RBAC。**Day 1 evening 紙上設計就位才能 4h 完成** |
| 4:00–6:00 | GitHub Actions CD | push → build → push ECR → SSH to EC2 → `kubectl apply`。**static AWS key in GH Secret**（OIDC 移到 Phase 2.5） |
| 6:00–6:30 | Frontend 上 CF Pages | Connect GH repo、build command `cd frontend && npm run build`、env var `VITE_API_URL` 指 CF Tunnel URL |
| 6:30–7:00 | pg_dump CronJob | Postgres 備份到 S3、面試「你怎麼 backup」直接答得出來 |
| 7:00–7:45 | **Postgres restore drill** | **「測過的 backup 才是 backup」**：砍 Postgres pod + 刪 PVC → 用 S3 dump restore → 驗 row count match。錄成 demo gif / asciinema、面試直接秀 |
| 7:45–8:00 | Cost Explorer 截圖 + 收尾 | 截圖證明 < $5 花費 |

**砍掉的時段**（Senior SRE 建議）：
- ~~Day 2 README polish~~ → **隔天早上喝咖啡寫 45 min**、品質翻倍
- ~~Day 2 HackMD blog~~ → **週末早上寫**、不要剛蓋完就寫

### EC2 開關機紀律（每天結束）

```bash
# Day 1 / Day 2 結束時
aws ec2 stop-instances --instance-ids <id>   # 不 terminate、cluster 狀態保留在 EBS
# 隔天上工
aws ec2 start-instances --instance-ids <id>
# EIP 不會變、k3s 自動拉起、kubectl 一接就回來
```

**手機鬧鐘設好**：每天 22:00 stop。

---

## 5. Phase 2 課表（4-6h 樂觀、8-10h 實際）

**時間估算修正**（Senior SRE re-review 指出原估算嚴重低估）：

| 時段 | 主題 | 樂觀 | 真實 |
|---|---|---|---|
| 0:00 | Terraform EKS module（首次 apply） | 0:45 | **1:15**（Academy Lab IAM 在 `iam:CreateOpenIDConnectProvider` 常 fail）|
| | EBS CSI driver + `gp3` StorageClass | 0:30 | 0:45 |
| | Postgres StatefulSet 改 EBS PV | 0:30 | 0:45 |
| | **AWS Load Balancer Controller + IRSA 設定**（給 controller 自己用）| 0:45 | **2:00**（**EKS 最痛的一段**：OIDC provider + ServiceAccount + role ARN + trust policy 對齊）|
| | Ingress：Traefik → ALB（改 annotation） | 0:30 | 1:00（前提是 ALB Controller 健康；不健康就撞 503 牆）|
| | Image pull：拿掉 imagePullSecret | 0:15 | 0:30 |
| | Smoke test + ALB 503 buffer | 1:00 | 2:00 |
| | **Total** | **4:15** | **8:15** |

**Phase 2 簡化決策**：
- ~~Worker IRSA~~ → 改用 EKS node group role（妥協、Phase 2.5 補上）
- ~~GH Actions OIDC~~ → 用 static AWS key in GH Secret（妥協、Phase 2.5 補上）
- Postgres 留 in-cluster（**不**搬 RDS、Phase 2.5 開 db.t4g.micro 90 min 一次性驗證即可）

**Phase 2 結束狀態**：同一份 manifest 在 EKS 上跑通、ALB Ingress / EBS CSI / EKS provisioning 摸過、HackMD #2 寫完。

---

## 6. 加分項

### 內建 Phase 1（必做、已排進課表）

| 項目 | 時間 | 排在 | Value |
|---|---|---|---|
| `kubectl top` + 真實 resource 調校 | 0 額外（內嵌 Day 1 5:30-6:00） | Day 1 | 證明你會基於數據調 limits |
| pg_dump CronJob 備份 S3 | 30 min | Day 2 6:30-7:00 | 「我怎麼 backup」面試標準題 |
| **Postgres restore drill** | 45 min | Day 2 7:00-7:45 | **單一最強 portfolio item**。Dutch SRE 原話：「測過的 backup 才是 backup」 |
| Cost Explorer 截圖 | 15 min | Day 2 7:45-8:00 | 視覺證明 cost-consciousness |

### 移到 Phase 2.5（時間不夠的加分項）

| 項目 | 時間 | Value |
|---|---|---|
| NetworkPolicy 一個 namespace | 15 min | 「L4 segmentation 你會嗎」、blog #6 題材 |
| 真實 incident log 擴展成完整 postmortem | 45 min | timeline / 錯誤假設 / systemic lesson、blog #7 題材 |

---

## 7. 完成定義（Definition of Done）

### Phase 1 結束（兩天後，**作為 standalone resume-ready 交付**）
- [ ] Public GitHub repo：完整 Terraform code（EC2 + SG + EIP + ECR + S3 + IAM）
- [ ] EC2 上 k3s 跑、CF Tunnel 給 HTTPS、外網可打 `/health` 拿 200
- [ ] judge-worker 用 K8s Jobs API spawn sandbox（不再 mount docker.sock）
- [ ] Frontend 在 CF Pages、`*.pages.dev` URL 可用
- [ ] GitHub Actions push to main 自動 deploy
- [ ] pg_dump CronJob 跑、S3 backup 看得到
- [ ] **Postgres restore drill 驗過**（asciinema / gif 錄影 attached）
- [ ] Cost Explorer 截圖 attached to README
- [ ] **隔天早上**：README 完整章節 + 架構圖 + **「Trade-offs and Why」section**（見下方）
- [ ] **週末早上**：HackMD blog #1（DooD → K8s Jobs 重寫）發布
- [ ] Demo 影片錄好（2-3 min screen recording）

### README 必含「Trade-offs and Why」section（Dutch SRE 強烈要求）

把每個 shortcut 明寫、避免 hiring panel 解讀成「cuts corners」：

```markdown
## Trade-offs Made and Why

| Shortcut | Reason | Next step |
|---|---|---|
| Cloudflare Tunnel instead of ALB+ACM+Route53 | No custom domain, free TLS, scope cut | Phase 2: ALB Ingress Controller + IRSA |
| Static AWS key in GH Secret | Phase 1 ship priority over auth modernization | Phase 2.5: GH Actions OIDC + STS AssumeRoleWithWebIdentity (blog #3) |
| Postgres in-cluster on local-path | Single-node k3s, no managed DB cost | Phase 2: EBS PV; Phase 2.5: validate against db.t4g.micro RDS (blog #5) |
| k3s single-node instead of multi-node EKS | Academy Lab risk + 2-day budget | Phase 2: EKS 2-node with same manifests (blog #2) |
| EC2 instance role shared by all pods | k3s has no IRSA | Phase 2.5: IRSA per ServiceAccount (blog #4) |
| No HPA / autoscaling | Single replica demo | Phase 3: HPA + cluster autoscaler |
| No cert-manager / TLS automation | CF Tunnel handles TLS termination | Phase 3 (if custom domain): cert-manager + Let's Encrypt |
```

**這個表格 15 min 寫完、改變 hiring 印象**：每個 shortcut 變成「knows the trade-off」而不是「cuts corners」。

### Phase 2 結束（之後）
- [ ] Terraform EKS module 一鍵起 cluster
- [ ] 同一份 manifest 在 EKS 上跑（只換 Ingress / StorageClass / Secret）
- [ ] README 加 Phase 2 章節 + 雙架構圖（k3s vs EKS）
- [ ] HackMD #2 發布（k3s → EKS 遷移踩坑）

### Phase 2.5（後續 blog 題材）
- [ ] blog #3：GH Actions OIDC 取代 static AWS key
- [ ] blog #4：IRSA per-SA 取代 node role
- [ ] blog #5（選）：90 min RDS 驗證
- [ ] blog #6：NetworkPolicy + L4 segmentation
- [ ] blog #7：把 Day 1+2 真實 incident log 擴成完整 postmortem（timeline + 錯誤假設 + systemic lesson）

### 履歷 bullet（Phase 1 結束就能寫）
> Deployed full-stack application to AWS using k3s on EC2, Cloudflare Pages, S3, ECR, Terraform, GitHub Actions CI/CD. Refactored Docker-socket-based judge worker to Kubernetes Jobs API for cloud-native portability. Implemented Postgres backup via CronJob to S3, NetworkPolicy for pod-level segmentation. Migration to EKS planned in Phase 2.

---

## 8. Phase 2 滑坡風險（50/50 不會發生）

**研究生「下週末再做」常常變「永遠不做」**。對策：

1. **現在就 calendar 卡死具體 Saturday**（不是「兩週內」），手機行事曆 + 鬧鐘。建議日期：______（**填上具體日期**）
2. **Phase 1 deliverable 必須當作 standalone resume artifact**：blog #1 發布、README 完整、demo 影片錄好。**就算 Phase 2 永遠沒做也完整**
3. **如果三週後 Phase 2 還沒做**：改寫「k3s vs EKS: why I chose k3s for the MVP」這篇 blog、把缺口變成 trade-off narrative

---

## 9. 業界優先序（TW DevOps/SRE Junior，2026）

**Must（80%+ JD）**
1. kubectl 流暢
2. **Linux 基本**（`systemd`/`journalctl`/`ss`/`tcpdump`/`strace`）
3. **CI/CD pipeline**
4. Docker / Dockerfile
5. 一家託管 K8s（**EKS — Phase 2 補上**）
6. Terraform（讀 module > 寫 module）
7. **Networking basics**（CIDR / DNS / NAT / L4 vs L7）

**Nice（40-60% JD）**
8. **ArgoCD / GitOps**
9. Prometheus + Grafana + PromQL
10. Ingress + cert-manager + TLS
11. Helm
12. Secrets management
13. On-call / alerting 哲學（Google SRE Book Ch.6）

---

## 10. 面試 Q&A 預習

**Q: 你 pod 怎麼拿 AWS 金鑰？**
> Phase 1 用 EC2 instance role、所有 pod 共用（k3s 沒 IRSA）。Phase 2 上 EKS 暫時用 node group role、Phase 2.5 補 IRSA 改成每個 SA 一張 role、最小權限。原本想第一版上 IRSA、但 OIDC trust policy 設定吃 2h、所以妥協後寫一篇 migration blog。

**Q: GH Actions 怎麼認證 AWS？**
> 第一版 static AWS key in GH Secret（5 min 設好）。長期不對，因為長效 secret 外洩風險高。所以 Phase 2.5 改 OIDC：GH 簽 JWT、AWS 信任、用 STS `AssumeRoleWithWebIdentity` 換 1h 短效金鑰，沒長期 secret。

**Q: 為什麼選 k3s 不直接 EKS？**
> 學生 lab 預算 + 時間限制下的風險管理。k3s 30 秒裝好、不被 cloud-managed 細節隱藏、學 K8s 純度高。同一份 manifest 後來搬 EKS 90% 不動、只換 Ingress / StorageClass。這是業界 MVP → prod 真實流程。

**Q: 為什麼 Postgres 沒搬 RDS？**
> 兩天 Phase 1 範圍限制、prod 一定要搬 RDS。搬法已知：建 db parameter group、SG 開 5432 from EKS、`pg_dump` 灌進去（或 DMS）、connection pool 走 RDS Proxy、secret rotation 走 Secrets Manager。

**Q: 怎麼 backup？**
> Phase 1 用 CronJob 跑 `pg_dump` 上 S3，14 天 lifecycle。Prod 會用 RDS automated backup + PITR + cross-region 副本。

**Q: 你怎麼 debug pod 起不來？**
> `kubectl describe pod` 看 Events、`kubectl logs --previous` 看上一次 crash log、`kubectl get events --sort-by=.metadata.creationTimestamp`、最後 `kubectl debug` ephemeral container。常見：image pull 401、liveness probe 太緊、resource limit 太小被 OOMKilled、ConfigMap/Secret 沒掛對。

---

## 11. 風險與應變

| 風險 | 機率 | 應變 |
|---|---|---|
| Academy Lab 不能開 t3.large | 低 | 開工前驗證已涵蓋 |
| Phase 1 Day 1 cloudflared tunnel 接不通 | 低（已預建） | fallback：EC2 SG 直開 80、HTTP only |
| Phase 1 Day 2 spawner 重寫卡住 | 中 → 低（已預設計） | 4h hard stop、commit WIP、面試講設計也算 |
| 忘記 stop EC2 過夜 | 中 | 鬧鐘 + 排進 shell history |
| Phase 2 EKS 撞牆超過 10h | 中 | 保留 Phase 1 為 completed、Phase 2 標 partial、blog #2 寫「撞了什麼牆」也是內容 |
| Phase 2 永遠沒做 | 中 | 第 8 節對策已 cover |
| Academy Lab 額度耗盡 | 低 | 預估 Phase 1+2 ~$5、遠低於 $50 |

---

## 12. 成本估算

### Phase 1（兩天、t3.large 晚上 stop）
| 資源 | 兩天合計 |
|---|---|
| EC2 t3.large × 10h/day | ~$1.66 |
| EBS 30GB gp3 | ~$0.16 |
| Elastic IP（attached） | $0 |
| ECR / S3 / 流量 | ~$0.30 |
| Cloudflare Pages / Tunnel | $0 |
| **Phase 1 合計** | **~$2.10** |

### Phase 2（8-10h 真實估算）
| 資源 | 合計 |
|---|---|
| EKS control plane × 10h | $1.00 |
| EC2 worker × 2 × 10h | $0.83 |
| NAT Gateway × 10h | $0.45 |
| ALB × 10h | $0.23 |
| 其他 | $0.30 |
| **Phase 2 合計** | **~$2.81** |

**總計 ~$5、Academy Lab $50 額度綽綽有餘**。

---

## 13. 不在範圍

- Multi-cloud（Azure $20 留著之後學 AKS）
- Service Mesh、跨 region / DR
- 完整 observability 上雲（Loki → CloudWatch、Prom → AMP）
- 抄襲偵測、Email worker 已知漏洞修補
- Frontend Dockerfile（CF Pages 直接 build static）
