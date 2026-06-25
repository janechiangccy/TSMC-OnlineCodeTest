# Online Code Test

NTHU Cloud Native 期末專案——線上程式測驗平台。User 提交 Python / C++ code，
backend 排隊送進判題 sandbox、回傳 verdict。

> ## 關於這個 Fork
>
> 本專案原為 NTHU 雲端原生課程的**團隊期末作品**，模組分工見下方 [Roles](#roles)。
> 此 Fork 由我（Jane Chiang / janechiangccy）維護，目的是練習把整個專案**部署上 AWS**
> （k3s on EC2、ECR、S3、Terraform、GitHub Actions CI/CD）。
> 上雲部署的部分為我獨立完成；原專案的 backend / worker / sandbox 等模組為團隊成員共同開發。
> 部署規劃見 [`docs/cloud-migration-plan.md`](docs/cloud-migration-plan.md)。

## Architecture

### 本地開發（docker-compose）

```
browser → frontend → nginx → backend (FastAPI) ─┬─ pg (PostgreSQL)
                                                ├─ (app_logs Volume) → Promtail → Loki ───┬➔ Grafana
                                                ├─ Metrics / Exporter → Prometheus ───────┘
                                                └─ Redis Queue ─┬─ [submissions:pending] → judge-worker → docker run sandbox:{python,cpp}
                                                                └─ [messages:email] → email-worker → SMTP → mailhog (Web UI: :8025)
```

### 雲端部署 — Phase 1（k3s on AWS）

把同一套服務搬上 AWS：前端靜態檔放 Cloudflare Pages，`/api` 由 Pages Function
反向代理進 EC2 上的單節點 k3s；image 存 ECR、考生提交原始碼與 Postgres 備份存 S3；
push 到 `main` 由 GitHub Actions 自動部署。

```
                  GitHub Actions CD：push main ─▶ build image ─▶ SSH 匯入 k3s ─▶ rollout
                                                        │
瀏覽器 ──HTTPS──▶ Cloudflare Pages（*.pages.dev，前端 SPA）
                    │
                    └─ Pages Function 反代 /api/* ──HTTP──▶ EC2 EIP : 30080（NodePort）
                                                                │
      ┌──────────────── k3s 單節點（EC2 / us-east-1）───────────┴──────────────┐
      │                                                                        │
      │   backend (FastAPI) ──┬── pg（Postgres StatefulSet + local-path PVC）   │
      │         ▲             ├── redis（queue）                                │
      │         │             └── CronJob: pg_dump ──▶ AWS S3（定時備份）        │
      │     cloudflared                                                         │
      │   （CF Quick Tunnel，後端 HTTPS 公開入口 /health）                       │
      │                                                                        │
      └────────────────────────────────────────────────────────────────────────┘
          backend image ◀── ECR              考生提交原始碼 ◀──▶ AWS S3
```

- **Cloudflare Pages**：前端 SPA（`*.pages.dev`），全球 CDN + 免費 HTTPS。
- **Pages Function**：把 `/api/*` 反代到後端，扮演雲端版的 dev proxy；瀏覽器與前端同源、無 CORS。因 Cloudflare Function 的 `fetch()` 不能連裸 IP（error 1003），反代目標用 EC2 的固定 public DNS（搭配固定 EIP）。
- **EC2 + EIP + NodePort 30080**：固定公網入口；k3s 的 NodePort 把外部流量導進叢集內的 backend pod。
- **k3s（單節點）**：backend (FastAPI)、pg (StatefulSet)、redis、cloudflared、pg_dump CronJob。
- **cloudflared**：Cloudflare Quick Tunnel，提供後端一個 HTTPS 公開入口（如 `/health`）。
- **ECR / S3**：ECR 存 backend image；S3 存考生提交原始碼與 Postgres 定時備份。
- **GitHub Actions CD**：push `main` → build image → SSH 匯入 k3s containerd → `kubectl rollout`。
- **Terraform**：以 IaC 描述 EC2 / Security Group / EIP / ECR / S3 / IAM。

> judge-worker 改用 K8s Jobs API spawn sandbox（取代掛載 `docker.sock` 的 DooD）的 spawner 已完成，叢集整合與監控 / 通知等為後續階段工作。

## Trade-offs Made and Why

Phase 1 在有限時間 + AWS Academy Learner Lab 限制下交付，以下每個取捨都標明原因與下一步，而非隱藏：

| 取捨 | 原因 | 下一步 |
|---|---|---|
| 前端 `/api` 經 CF Pages Function 反代到 EC2 NodePort，該段為 **HTTP 明文** | 無自訂域名 → 不能用 Named Tunnel；CF Function `fetch()` 不能連裸 IP（error 1003），改用固定 EIP 的 public DNS | 升級 Cloudflare **Named Tunnel**（買域名）→ 全程 HTTPS、免開對外 port |
| NodePort 30080 對 `0.0.0.0/0` 全開 | Pages Function 出口 IP 不固定，無法以來源 IP 限制 | Named Tunnel 後關閉 NodePort，後端只走加密通道 |
| 後端對外用 Cloudflare **Quick** Tunnel（URL 會變） | 無自訂域名、免費 TLS、範圍裁減 | Phase 2：Named Tunnel 或 ALB + ACM + Route53 |
| GitHub Actions 用 static SSH key 直送 EC2 部署 | Phase 1 以交付優先；Learner Lab 無穩定 OIDC | Phase 2.5：GH Actions OIDC + STS AssumeRoleWithWebIdentity |
| AWS STS 臨時憑證存 k8s Secret、手動刷新 | Learner Lab 無 IRSA，憑證每次 session 過期 | Phase 2.5：IRSA per ServiceAccount，自動取得短期憑證 |
| Postgres 跑在叢集內（StatefulSet + local-path PVC） | 單節點 k3s、省 managed DB 成本 | Phase 2：EBS PV；Phase 2.5：對照 RDS |
| k3s 單節點，而非多節點 EKS | Academy Lab 風險 + 兩天預算 | Phase 2：EKS 多節點跑同一份 manifest |
| 單 replica、無 HPA / autoscaling | demo 規模 | Phase 3：HPA + cluster autoscaler |

## Roles

- **A. Sandbox & Compute + D. Platform & Obs** — jane
- **B. Backend + C. Worker / Queue** — Shuan0402

## Local Development

需要：Docker Desktop（或 Linux 的 Docker Engine + Compose v2）。

Windows 的 Git 預設可能會將 shell 腳本檔案轉換為 CRLF 換行符號。這會導致 Docker 映像檔內的 Linux 殼層 (Shell) 無法正確解析 `entrypoint.sh`，評測時會對 C++ 或 Python 回傳 **RE (Runtime Error)**。

**解決方案：**
1. 在本地執行以下 Git 設定，防止未來 Checkout 時自動將換行符號轉換為 CRLF：
   ```bash
   git config --global core.autocrlf false
   ```
2. 將專案中的 shell 檔案換行符號轉換回 LF。您可以使用 IDE (例如 VS Code) 將檔案的換行符號設定為 `LF`，或者在專案根目錄下使用 Python 進行一鍵轉換：
   ```bash
   python -c "for f in ['judge-sandbox/images/cpp/entrypoint.sh', 'judge-sandbox/tests/run.sh', 'scripts/e2e/helpers/verify-password-hash.sh']: content = open(f, 'rb').read().replace(b'\r\n', b'\n'); open(f, 'wb').write(content)"
   ```
3. **重新編譯** Sandbox 映像檔以套用 LF 換行符號（必須加上 `--no-cache` 以免使用舊快取）：
   ```bash
   docker build --no-cache -t sandbox:cpp judge-sandbox/images/cpp
   ```

### 第一次 setup

```bash
cp .env.example .env                                              # 填 JWT_SECRET 等
docker build -t sandbox:python judge-sandbox/images/python
docker build -t sandbox:cpp    judge-sandbox/images/cpp
```

### 跑 stack

```bash
docker compose up -d                          # 起 backend + pg
curl http://localhost:8000/health             # → {"status":"ok"}
docker compose logs -f backend                # debug
docker compose restart backend                # 改 code 後重啟
docker compose up -d --build backend          # requirements.txt 改了
docker compose down [-v]                      # 停（-v 砍 DB）
```

### 資料庫初始化與測試資料灌入 (Database Initialization & Seeding)

當您首次啟動服務，或是執行 `docker compose down -v` 導致資料庫被清空時，需要重新初始化資料庫並灌入測試資料：

1. **基本測試帳號與資料庫結構初始化**
   本專案在 `backend` 啟動時會自動執行 `python app/db/init_db.py` 以建立 Table 結構，並建立預設的系統測試帳號（包含 `admin@nthu.edu.tw` / `password123` 等）。

2. **手動測試資料灌入 (適用於一般手動測試與 Demo)**
   若要登入考生帳號、建立考試或進行程式碼提交測試，您需要執行以下指令以建立 `demo_candidate`、`demo_questioner` 以及範例題目「兩數相加 (demo)」：
   ```bash
   docker compose exec backend python -m app.scripts.seed_demo_scenarios
   ```

3. **端到端 (E2E) 測試資料灌入 (適用於 Playwright 測試)**
   若您需要執行 Playwright 端到端測試，請分別執行以下指令來灌入對應的測試情境資料：
   ```bash
   # 灌入考生端 E2E 測試資料
   docker compose exec backend python -m app.scripts.seed_e2e_candidate
   
   # 灌入面試官端 E2E 測試資料
   docker compose exec backend python -m app.scripts.seed_e2e_interviewer
   ```


### 測試與開發環境分流
專案採用環境感知建置：正式環境維持極致精簡與資安加固；本地開發與 CI 測試階段則會自動注入 `pytest` 等開發期工具。
#### 變更套件依賴
- 核心業務套件（如新框架、驅動）：請寫入 `backend/requirements.txt`
- 輔助開發套件（如測試、Linter）：請寫入 `backend/requirements-dev.txt`
#### 開發期建置與測試
```bash
# 編譯帶有開發期依賴（BUILD_ENV=development）的後端映像檔
docker build --build-arg BUILD_ENV=development -t backend:dev ./backend

# 全服務重啟建置
docker compose down
docker compose up -d

# 執行本地單元測試
docker compose exec backend pytest
```

### 系統觀測與日誌
已整合 Grafana 全自動預配置（Provisioning），`docker compose up -d` 啟動時會自動綁定資料源並掛載儀表板。
- **實時觀測入口**： `http://localhost:3001`
  - 預設帳密：`admin` / `admin` (或讀取 `.env` 中的 `GRAFANA_PASSWORD`)
- **Dashboards 儀錶板**
  - 登入後點擊左側選單 **Dashboards**，選擇 `Online Code Test - FastAPI Backend Matrix` 看板，實時監控 QPS 流量山峰與 P95 Latency 效能防線。
- **Explore 追蹤查詢**
  - 點擊左側選單 **Explore**，左上角數據源下拉選單直接切換至 **Loki**，於查詢列輸入 LogQL `{service="backend"}`，即可免進終端機、實時滾動刨出後端結構化 JSON 日誌流。



### 測 sandbox（手動，沒進 compose）

```bash
echo "print(2+2)" | docker run --rm -i sandbox:python   # 4
printf '#include <iostream>\nint main(){std::cout<<2+2;}\n' \
  | docker run --rm -i sandbox:cpp                       # 4
```
