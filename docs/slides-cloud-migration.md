---
marp: true
theme: default
paginate: true
size: 16:9
header: 'Online Code Test — 上雲部署（Phase 1：docker-compose → k3s on AWS）'
style: |
  section {
    font-family: -apple-system, "PingFang TC", "Microsoft JhengHei", sans-serif;
    font-size: 22px;
  }
  h1 { color: #1e40af; font-size: 38px; }
  h2 { color: #1e3a8a; }
  h3 { color: #1e3a8a; font-size: 26px; }
  table { font-size: 17px; }
  th { background: #1e40af; color: #fff; }
  code { background: #f1f5f9; padding: 1px 6px; border-radius: 3px; font-size: 17px; }
  pre { background: #1e293b; color: #e2e8f0; font-size: 15px; border-radius: 6px; line-height: 1.35; }
  .green { color: #16a34a; font-weight: bold; }
  .accent { color: #ea580c; font-weight: bold; }
  .big { font-size: 64px; font-weight: bold; color: #ea580c; }
  .quote {
    border-left: 4px solid #1e40af;
    padding-left: 16px;
    color: #475569;
    font-style: italic;
  }
  .factor {
    display: inline-block;
    background: #dbeafe;
    color: #1e40af;
    font-size: 16px;
    padding: 3px 12px;
    border-radius: 12px;
    font-weight: bold;
    margin: 6px 0 16px 0;
  }
  .factor-star {
    display: inline-block;
    background: #fed7aa;
    color: #9a3412;
    font-size: 16px;
    padding: 3px 12px;
    border-radius: 12px;
    font-weight: bold;
    margin: 6px 0 16px 0;
  }
---

# Online Code Test
## 從 docker-compose 到雲端 — Phase 1

**k3s on AWS**　｜　Cloudflare Pages · ECR · S3 · GitHub Actions CD · Terraform

<span class="factor">Cloud Native 期末專案 · 上雲部署</span>

---

## 一句話總覽

把同一套服務，從**單機 docker-compose**搬上**雲端 Kubernetes（k3s on EC2）**。

- 前端 → **Cloudflare Pages**（全球 CDN + 免費 HTTPS）
- `/api` → **Pages Function 反代** → EC2 上的 k3s
- image → **ECR**；提交原始碼 / 備份 → **AWS S3**
- push `main` → **GitHub Actions** 自動部署

> 應用程式碼幾乎不動，改變的是**怎麼跑、怎麼上線、怎麼對外**。

---

## 核心差異：docker-compose vs 雲端

| 面向 | 本地 docker-compose | 雲端 Phase 1（k3s on AWS） |
|---|---|---|
| 編排 | docker-compose | Kubernetes（k3s 單節點 / EC2） |
| 服務單位 | container | Pod / Deployment / StatefulSet |
| 對外入口 | nginx `:80`（同機） | CF Pages + Pages Function → EC2 NodePort |
| 前端托管 | nginx 靜態 | Cloudflare Pages（`*.pages.dev`） |
| Image 來源 | 本機 `docker build` | ECR（push / pull） |
| 資料庫 | pg container + volume | pg StatefulSet + local-path PVC |
| 物件儲存 | MinIO container | AWS S3 |
| 設定 / 機密 | `.env` 檔 | k8s Secret |
| 部署方式 | `docker compose up` | GitHub Actions CD（push 自動） |
| HTTPS | 無（`http://localhost`） | Cloudflare（Pages + Tunnel） |
| 備份 / IaC | 無 | CronJob `pg_dump`→S3 · Terraform |

---

## 本地架構（docker-compose）

```
browser → nginx → backend (FastAPI) ─┬─ pg (PostgreSQL)
                                     ├─ redis queue → judge-worker → docker run sandbox
                                     └─ MinIO（物件儲存）
```

- 全部跑在**一台機器**，一個 `docker compose up` 拉起所有服務。
- 對外靠 **nginx**；服務間用 compose 網路、以服務名互連。
- 開發時前端 `/api` 由 **Vite dev proxy** 轉給 backend。

---

## 雲端架構（Phase 1 · k3s on AWS）

```
        GitHub Actions CD：push main ─▶ build ─▶ SSH 匯入 k3s ─▶ rollout
                                            │
瀏覽器 ─HTTPS▶ Cloudflare Pages（*.pages.dev，前端 SPA）
                │
                └ Pages Function 反代 /api ─HTTP▶ EC2 EIP:30080（NodePort）
                                                      │
   ┌────────── k3s 單節點（EC2 / us-east-1）──────────┴─────────┐
   │  backend (FastAPI) ─┬─ pg（StatefulSet + local-path PVC）  │
   │                     ├─ redis（queue）                      │
   │                     └─ CronJob pg_dump ─▶ AWS S3（備份）    │
   │  cloudflared（Quick Tunnel · 後端 HTTPS 入口 /health）      │
   └────────────────────────────────────────────────────────────┘
      backend image ◀ ECR          提交原始碼 ◀▶ AWS S3
```

---

## 關鍵差異：`/api` 請求怎麼到後端

**本地（開發）**
```
browser → Vite dev proxy → backend     （proxy 只存在於 npm run dev）
```

**雲端**
```
browser ─HTTPS▶ CF Pages ─Pages Function 反代▶ EC2 DNS:30080 ▶ backend
```

- `npm run build` 後 **Vite proxy 消失** → 用 **Pages Function** 在雲端補回 proxy 角色。
- 瀏覽器只跟 `*.pages.dev` 同源 → **無 CORS**。
- <span class="accent">CF Function 的 fetch 不能連裸 IP（error 1003）</span> → 反代目標改用 EC2 固定 **public DNS**（搭配固定 EIP）。

---

## Trade-offs（先求通、再求好）

| 取捨 | 下一步 |
|---|---|
| 反代段 **HTTP 明文**（裸 IP 1003 → 用 EC2 DNS） | Named Tunnel → 全程 HTTPS |
| NodePort `0.0.0.0/0` 全開 | Named Tunnel 後關閉對外 port |
| Quick Tunnel URL 會變 | Named Tunnel / ALB + ACM |
| static SSH key 部署 · STS 憑證手動刷新 | GH OIDC · IRSA（Phase 2.5） |
| pg in-cluster · k3s 單節點 · 無 HPA | EKS 多節點 · EBS/RDS · HPA（Phase 2–3） |

<span class="factor-star">每個 shortcut 都標明原因與下一步，而非隱藏</span>

---

## 小結

- **同一套程式**，從 docker-compose 搬上 k3s on AWS。
- 差異集中在 **編排、對外入口、image / 儲存、部署、TLS**。
- 用 **Cloudflare Pages + Pages Function** 解決前端上雲與 `/api` 反代。
- 取捨透明、roadmap 清楚（Named Tunnel → EKS → IRSA）。

<span class="factor">Phase 1：可公開存取 · 自動部署 · 有備份的雲端版本 ✅</span>
