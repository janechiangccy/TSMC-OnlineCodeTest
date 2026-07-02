# Online Code Test — 測試對照表

簡報內所有測試縮寫的完整名稱與對應 spec 檔位置。

## 編號規則

```
{角色代碼}-{User Story 編號}.{AC 編號}
```

- **角色代碼**
  - `SE` = System Engineer（系統工程師視角）
  - `I` = Interviewer（面試官視角）
  - `Q` = Questioner（出題者視角）
  - `C` = Candidate（考生視角，coverage gaps 內使用）

- **AC** = Acceptance Criteria（驗收條件）

範例：`SE-1.2` = System Engineer 的 User Story 1 第 2 條 AC

---

## 測試金字塔（4 層共 391 passed）

| 層級 | 類型 | 工具 | 通過數 | 說明 |
|---|---|---|---|---|
| L4（頂） | E2E | Playwright | 29 | 跨 UI + Backend + DB + Worker，最少最慢但覆蓋最廣 |
| L3 | Integration | Judge Worker pytest | 33 | sandbox spawning、verdict mapping，是 unit / E2E 中間 |
| L2 | Unit (Frontend) | Vitest + RTL | 115 | React components / hooks / contexts |
| L1（底） | Unit (Backend) | pytest | 214 | API endpoints / services / models，最多最快最基礎 |

> 金字塔「底 → 頂」是按 **測試類型 + 數量** 分層、不是執行順序。
> DB 沒有「獨立 DB unit test」— 因為 PostgreSQL 是現成軟體；應用層怎麼用 DB 是被 backend pytest 透過 test database 直接驗證的。

---

## SE — System Engineer 系統工程師（5 條）

> 檔案：`scripts/e2e/regression-system-engineer.spec.js`

| 編號 | 完整名稱 | 對應 12-Factor |
|---|---|---|
| **SE-1.1** | 20 筆併發提交、p95 回應時間 < 2s 且立刻拿到非終結狀態 | 8. Concurrency |
| **SE-1.1 補** | POST 後 MinIO bucket 應出現 `{submission_id}.py` object | 4. Backing services |
| **SE-1.2** | 5 筆併發提交時 redis processing list 同時 in-flight 數受控 | 8. Concurrency |
| **SE-2.1** | docker compose 起得起來、核心 services 都 healthy | 9. Disposability + 10. Parity |
| **SE-2.2** | backend / worker 容器讀到的關鍵 env 走 service-name 邊界 | 3. Configuration management |

---

## Q — Questioner 出題者（7 條）

> 檔案：`scripts/e2e/regression-questioner.spec.js`

| 編號 | 完整名稱 | 對應 12-Factor |
|---|---|---|
| **Q-1.1** | questioner 透過 UI 建題後 DB 有 problem + 一對多 testcase | — |
| **Q-1.2** | candidate 提交無窮迴圈、judge worker 應在 time_limit 內判 TLE | — |
| **Q-1.3** | 提交僅通過 1/2 testcase 時 score 為通過權重總和（partial credit）| — |
| **Q-2.1** | 超過 cgroup 記憶體上限的提交應被沙箱擋下（非 AC）| — |
| **Q-2.1 (CPU)** | sandbox cgroup CPU quota 已套用（讀 `/sys/fs/cgroup` 驗）| — |
| **Q-2.2** | 沙箱內網路連線應被阻斷（外連不會成功）| — |
| **Q-2.3** | 切換視窗 / 大量貼上會被前端攔截並顯示警示橫幅 | — |

---

## I — Interviewer 面試官（8 條，含 1 fixme）

> 檔案：`scripts/e2e/regression-interviewer.spec.js`

| 編號 | 完整名稱 | 對應 12-Factor |
|---|---|---|
| **I-1.1** | 建立 candidate 後 DB 密碼是 hash 且 `verify_password` 通過 | 4. Backing services（跨 UI / DB） |
| **I-1.2** | 新建 candidate 登入後只能進考生介面、staff 路由全擋 | — |
| **I-2.1** | 建立草稿時的難度配額在 ExamDetail 重整後仍保留 | — |
| **I-2.2** | 手選 + 自動生成，題目 ID 不重複且配額吻合 | — |
| **I-2.3** | candidate 透過 API 對未指派 problemId 提交會被擋 | — |
| ~~**I-3.1**~~ | (fixme — 後端 / 前端皆未實作，被移到 coverage-gaps 內測 UI) | — |
| **I-3.2** | interviewer 進結果頁點題目能看到 testcase 明細表 | — |
| **I-3.3** | CE 與「此題目無提交紀錄」在後台都能正常顯示 | — |

---

## Coverage Gaps（補規格缺口，5 條）

> 檔案：`scripts/e2e/regression-coverage-gaps.spec.js`
> 這幾條原本沒被任何 spec 覆蓋到、後來補上。

| 編號 | 完整名稱 |
|---|---|
| **C-1.2** | C++ 提交走得通（編譯 + 執行 + 拿到非 CE 結果）|
| **C-2.2** | POST submission 後立刻關掉 client，judge 仍會完成 |
| **C-3.2** | POST 題目時所有 testcase `is_sample=false` 應該被 backend 擋下 |
| **C-3.4** | 執行期錯誤的 stderr 摘要應該渲染在考生結果頁 |
| **I-3.1** | interviewer 結果頁應提供分數區間 % 篩選器 UI |

---

## Candidate 子分組（A / B / C / D / E）

> 檔案：`scripts/e2e/regression-candidate.spec.js` + `regression-candidate-data.spec.js`
> Candidate 13 條 user-story 細分成 5 個主題群：
> - **A** = 帳號 / 權限 / 路由保護
> - **B** = 考試列表頁
> - **C** = 作答頁（含 URL 路由保護）
> - **D** = 提交流程
> - **E** = 結果頁

| 群組 | 編號 | 完整名稱 |
|---|---|---|
| A 帳號 | (反例) | 用錯誤帳密登入會看到錯誤訊息且不離開登入頁 |
| A | (反例) | Candidate 不能進入 staff 路由 |
| A | (反例) | 未登入訪問 /candidate/exams 會被導去登入頁 |
| **B** 列表 | **B1** | 考生考試列表只看到自己的，看不到別人的 |
| **B / E** | **B2/E3** | Ongoing 顯示「進行中」、Finished 顯示「已結束」|
| **B / D** | **B3反/D5** | 已結束考試在列表頁無「開始作答」鈕 |
| **C** 作答頁 | **C1反** | 用別人的 examId 打 /take URL 會被擋 |
| **C** | **C2** | take 頁渲染「時間限制」「記憶體限制」「範例測資」|
| **C** | **C3** | 切換語言會改變 Monaco model 的 language id |
| **D** 提交 | **D1** | 提交後前端立刻給「評判中」回應 |
| **D** | **D5** | 直接打 /take URL 進入已結束的考試會被導去結果頁 |
| **E** 結果 | **E2** | 結果頁點「展開」會顯示 testcase 明細表（含 status / 耗時 / runtime_info） |

> 「**反**」字尾代表「**反向測試**」(negative test) — 驗「應該擋下/失敗的情境真的有被擋下」。
> 例如 `C1反` = 用別人的 examId 打 URL，正確行為是「被擋」，所以測「真的被擋」是反向驗證。

---

## L1 / L2 / L3 三層 E2E 測試

> 14 條 E2E spec 按「廣度 → 深度 → 防禦」分三層：

### L1 Smoke — 廣度（4 條，10 秒跑完）

每個角色一條主動線，確認系統還活。

| 檔名 | 對應角色 |
|---|---|
| `happy-path.spec.js` | Candidate（登入→提交→拿 AC） |
| `smoke-questioner.spec.js` | Questioner |
| `smoke-interviewer.spec.js` | Interviewer |
| `smoke-admin.spec.js` | Admin |

### L2 User Story 驗收 — 深度（30+ 條，2–5 分鐘）

對 HackMD spec 每條 AC 逐條驗證。

| 檔名 | 條數 |
|---|---|
| `regression-candidate.spec.js` + `regression-candidate-data.spec.js` | 13 |
| `regression-interviewer.spec.js` | 7 |
| `regression-questioner.spec.js` | 7 |
| `regression-system-engineer.spec.js` | 5 |
| `regression-coverage-gaps.spec.js` | 5 |

### L3 Bug 回歸 — 防禦（4 條，1 分鐘）

每個都是已修 bug 的守門測試，源頭是手測發現的問題。流程：

```
手測 → 發現 bug → 寫 Playwright test 標 test.fail()
  → 修 bug → 拿掉 test.fail() 變正向斷言
  → 之後每次 commit 自動跑、bug 不復發
```

| 檔名 | 守住的 bug |
|---|---|
| `bug-questioner-input-crash.spec.js` | 出題者建立題目欄位崩潰 |
| `bug-interviewer-input-crash.spec.js` | 面試官建立考試欄位崩潰 |
| `bug-interviewer-nav-active.spec.js` | 側邊欄選單常駐 active |
| `bug-markdown-render.spec.js` | 題目敘述 Markdown 沒渲染 |

> **L3 不是手測本身**、是「**把手測發現的 bug 變成自動化守門**」。

---

## DB 為什麼沒有獨立金字塔層？

DB 邏輯實際被測，但不是在金字塔的獨立一層 — 因為：

1. **DB 本身（PostgreSQL）不需我們測** — 是現成軟體
2. **「應用層怎麼用 DB」由 backend pytest 214 條覆蓋** — 直接接 test database、不 mock
3. **跨層 E2E 也驗 DB 真實寫入** — 例如 I-1.1 docker exec 進 backend 查 DB hash、SE-1.1 補驗 MinIO + DB 物件數
4. **docker compose healthcheck** 確保 PostgreSQL 啟動健康才往下接 backend
