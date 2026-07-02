---
marp: true
theme: default
paginate: true
size: 16:9
header: 'Online Code Test — 系統測試與運維可靠性'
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
  code { background: #f1f5f9; padding: 1px 6px; border-radius: 3px; font-size: 18px; }
  pre { background: #1e293b; color: #e2e8f0; font-size: 16px; border-radius: 6px; }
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

<!-- _class: lead -->

# 系統測試與運維可靠性

### Online Code Test 期末專案

以 **12-Factor App** 為骨架的測試與監控

---

# 設計骨架 — 聚焦 3 條最強 12-Factor

## 都在「Disposability」分群，全有「設計 + 測試 + Demo」三層證據

| Factor | 對應投影片 | 證據 |
|---|---|---|
| **8. Concurrency** ★ | **S10 可擴展性** | env 一行 + SE-1.2 整合測試 + 現場 demo |
| **11. Logs** ★ | **S7 監控 stack · S8 / S9 Dashboard** | Promtail → Loki → Grafana 跨 service 集中查 |
| **9. Disposability** ★ | **S7 監控 stack** | 8 service 全 healthcheck + 啟動依賴串接 |

<br>

<div class="quote">12-Factor 不只是文件 — 是測試與監控同時守護的設計承諾</div>

---

<!-- _class: lead -->

### Part 1

# 系統測試與驗證

以 User Story 為核心的三層覆蓋 · 跨層手法驗 UI + DB + Worker

---

# 測試策略總覽

## 以 User Story 為核心、三層覆蓋

- **金字塔**：Unit → Integration → E2E 全層覆蓋
- **247 條 unit test ＋ 14 條 E2E spec**，全自動化
- 每條測試都對應一條 HackMD User Story 或修過的 bug

```
         [ E2E × 14 ]
       [ Worker × 33 ]
     [ Frontend × 115 ]
   [ Backend × 214 ]
   ─────────────────────
        261 tests
```



<div class="quote">不為了寫測試而寫測試 — 每條測試都對應一條規格或一個修過的 bug</div>

---

# Level 1 / 2 / 3 — 廣 → 深 → 防

| 層 | 名稱 | 用途 | 數量 | 跑多久 |
|---|---|---|---|---|
| **L1** | Smoke | 每個 role 主動線、系統還活 | 4 條 | 10 秒 |
| **L2** | User Story 驗收 | 對 HackMD 每條 AC 逐條驗 | 30+ 條 | 2–5 分 |
| **L3** | Bug 回歸 | 已修 bug 守門、不復發 | 4 條 | 1 分 |

### L1 Smoke
`happy-path` (Candidate) ＋ `smoke-{questioner,interviewer,admin}`

### L2 User Story 驗收
`regression-{candidate,interviewer,questioner,system-engineer}.spec.js`

### L3 Bug 回歸
`bug-{questioner-input,interviewer-input,interviewer-nav,markdown-render}.spec.js`

---

# 跨層測試手法 — UI ＋ DB ＋ Worker 一條 spec

## 不只 UI 看起來對，DB 寫的東西也對

**機制**：`data-problem-id` DOM hook ＋ `docker compose exec` wrapper

```
Playwright (UI) ──→ docker exec ──→ backend Python ──→ DB / Redis / MinIO / cgroup
                                                           ↑ 驗真實值
```

### 範例

- **I-1.1 建 Candidate 驗 hash** — UI 表單建帳號 → 同 spec 內查 DB 驗 `verify_password()`
- **SE-1.1 高併發削峰** — 20 並發提交 → 查 MinIO 物件數
- **Q-2.1 cgroup 限制** — 從 worker container `/sys/fs/cgroup/cpu.max` 讀真實值

<div class="quote">多數 E2E 只測 UI 表象 — 我們的測試會打進容器內部讀 DB、查 MinIO、甚至讀 cgroup 配額</div>

---

# 測試結果與證據

## 四個區塊全綠

| 區塊 | 數量 |
|---|---|
| Backend pytest | <span class="green">214 passed</span> |
| Judge Worker pytest | <span class="green">33 passed</span> |
| Frontend Vitest | <span class="green">115 passed</span> |
| Playwright E2E | <span class="green">29 passed</span> |
| **總計** | **<span class="green">391 passed</span>** |

- 證據檔：`scripts/e2e/artifacts/take-AC.png`（AC 徽章截圖）
- Playwright `--trace=retain-on-failure` — 失敗自動存 trace 重現
- 跑法一致：`docker compose exec backend pytest` / `npx playwright test`

---

<!-- _class: lead -->

### Part 2

# 運維與可靠性監控

三軸可觀測性（Log + Metric + Health）· ★ 11. Logs · 9. Disposability · 8. Concurrency

---

# 運維可靠性 — 可觀測性 Stack

<span class="factor-star">📐 11. Logs · 9. Disposability ★</span>

## Log ＋ Metric ＋ Health 三軸

```
backend / worker / email-wkr  ──stdout/file──→  Promtail ──→  Loki ──┐
                                                                      │
backend                       ──/metrics─────→  Prometheus ──────────┼──→  Grafana :3001
                                                                      │
docker compose healthcheck × 8 services  ─────────────────────────────┘
```

- **一個 `docker compose up` 啟動完整 stack**
- **8 service 全 healthcheck**（postgres / redis / minio / backend / loki / grafana / prometheus / mailhog）→ ★ **9. Disposability**
- **backend / worker / email-worker → Promtail → Loki → Grafana** 一條 LogQL 跨 service 查 → ★ **11. Logs**

---

# Dashboard #1 — Logs

![bg right:60% fit](../scripts/e2e/artifacts/grafana-overview.png)

<span class="factor-star">📐 11. Logs ★</span>

### `overview.json`
**跨 service log 聚合**

- Backend / Worker 日誌量
- ERROR / WARNING 計數
- Loki 為後端
- 一條 LogQL 查全部：  
  `{job="backend-and-worker"}`

---

# Dashboard #2 — Metrics

![bg right:60% fit](../scripts/e2e/artifacts/grafana-backend-metrics.png)

<span class="factor-star">📐 11. Logs ★</span>

### `backend-metrics.json`
**應用層 metric**

- QPS / 95th Latency
- HTTP Status / In-flight
- Memory / Uptime
- Prometheus scrape：  
  `backend:/metrics`

---

# 可擴展性的證明 ★ — 設計 ＋ 測試守門

<span class="factor-star">📐 8. Concurrency ★ — env-driven horizontal scaling</span>

### 設計（一行 env-driven）

```
worker:
  deploy:
    replicas: ${WORKER_CONCURRENCY:-1}
```

### Demo 現場：`WORKER_CONCURRENCY=4 docker compose up -d worker`

### 驗證：SE-1.2 整合測試

```
20 個並發提交 → Redis LLEN polling 看削峰 → MinIO 驗每個 submission 都寫入
```

<div class="quote">驗證設計 ≠ 文件，是有測試守門的承諾</div>

---

# 總結 — 3 條最強 12-Factor

## 全在 Disposability 群，全有「設計 + 測試 + Demo」三層證據

| Factor | 證據 |
|---|---|
| ★ **8. Concurrency** | env 一行 ＋ SE-1.2 整合測試守門 ＋ 現場 demo |
| ★ **11. Logs** | Promtail → Loki → Grafana 跨 service 集中查 |
| ★ **9. Disposability** | 8 service 全 healthcheck ＋ 啟動依賴串接 |

<div class="quote">不是「寫測試覆蓋」 — 是「每條 spec 都有對應證據」；不是「畫架構圖」 — 是「每條設計原則都有測試守門」</div>

### ⚠️ 待補：alerting（目前只有 dashboard、沒接 Alertmanager / Slack）

### Q & A
