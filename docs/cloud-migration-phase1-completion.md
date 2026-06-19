# Phase 1 完成筆記 — Online Code Test 上雲（k3s on EC2）

> 完成日 2026-06-19。範圍：把 docker-compose app 搬上單台 EC2 的 k3s。

## 架構
- 單台 EC2（Learner Lab, us-east-1, Ubuntu）跑 **k3s v1.35**，EIP 固定對外。
- 元件：**backend**(FastAPI) / **pg**(StatefulSet+PVC) / **redis** / **cloudflared**(CF Quick Tunnel → HTTPS)。
- Image：**ECR** private repo `octest-backend`；Mac 上 `docker build --platform linux/amd64` 後 push（EC2 無 docker）。

## 已完成
- **DB 由 Alembic 接管**：容器啟動跑 `alembic upgrade head` 自動建表（9 張）+ seed users/problems。
- **Postgres StatefulSet**：PVC 走 local-path，帳密由 `postgres-secret` 注入。
- **backend env 全走 secretKeyRef**：不再寫死明文密碼（修掉 `changeme` vs `octest123` 認證失敗）。
- **probes + resources**：startup/readiness/liveness 都掛 `/health`；加 requests/limits。
- **IaC**：`k8s/` 全進版控（postgres / backend / redis / cloudflared / secrets.example），**local / EC2 / GitHub 三地一致，檔案==線上**。
- **Secrets**：真值走密碼管理器 + 指令式 `kubectl create secret`；repo 只放假值範本，真值檔 gitignore。

## 關鍵設計決策（面試可講）
- **Secret 注入而非烤進 image**：換環境 / 輪替不用重 build。
- **startupProbe**：給「開機慢」的服務緩衝，啟動完成前不會被 liveness 重啟。
- **已知過期點**：ECR pull secret 12h 過期需重刷；cloudflared Quick Tunnel URL 隨 pod 重啟會變（臨時通道）。

## Phase 2.5 待辦（deferred）
- GitHub Actions CD（build → ECR → kubectl apply）。
- AWS Secrets Manager + External Secrets（取代指令式；需 IRSA）。
- 搬 EKS + IRSA；判題 worker DooD → K8s Jobs API。
- cloudflared 改 Named Tunnel（綁網域、固定 URL）。
