# Postgres 備份 + Restore Drill（災難復原演練）

> 「**測過的 backup 才是 backup**」。本文記錄 pg 備份到 S3 的機制，以及實際把資料庫毀掉再從 S3 救回來的演練。

## 架構

- **備份**：CronJob 每 5 分鐘 → `pg_dump` 整個 DB → gzip → 上傳 S3 backup bucket（`octest-pg-backups-*`，開 versioning）。
- **還原**：人工觸發（不放 CronJob —— 「人是扳機」）。用同一個 `pg-backup` image 跑 `restore.sh`。
- **工具 image**：`pg-backup`（`postgres:16` 自帶 `pg_dump`/`psql`，版本對齊叢集 pg；加 `awscli` 上傳/下載 S3）。
- 連線用 `postgres-secret`，S3 憑證用 `aws-creds`（臨時 STS，會過期需重刷）。

## 為什麼 pg_dump 而非 snapshot

- pg 自架在 k8s、用 **local-path**（節點本機磁碟）→ **沒有 EBS volume 可 snapshot**。
- pg_dump 是邏輯備份（純 SQL）→ 跨環境、跨版本可攜（k3s → EKS → RDS 都能還原），且方便做 restore drill。
- 資料量大或搬 RDS 時可再加 snapshot 做快速還原（互補，非互斥）。

## Restore Drill 步驟（在 EC2 上 `kubectl`，還原在叢集內 pod 跑）

```bash
# 0) 先確保有一個新鮮的「好備份」
sudo kubectl create job --from=cronjob/pg-backup pg-backup-pre-drill -n default

# 1) 💥 模擬災難：摧毀 pg（連資料磁碟）
sudo kubectl delete statefulset pg -n default
sudo kubectl delete pvc data-pg-0 -n default

# 2) 重建空 pg，確認資料真的沒了（應印 "Did not find any relations"）
sudo kubectl apply -f /home/ubuntu/postgres.yaml
sudo kubectl wait --for=condition=ready pod/pg-0 -n default --timeout=120s
sudo kubectl exec pg-0 -n default -- psql -U octest -d octest -c '\dt'

# 3) 🔄 還原：用 Job 跑 restore.sh（見 k8s/pg-restore-job.yaml 範本）
#    ⚠️ 用 Job，不要用 `kubectl run -it --rm`（attach 易逾時、輸出抓不到、pod 被 --rm 刪掉）
sudo kubectl apply -f /tmp/restore-job.yaml
sudo kubectl logs job/pg-restore -n default

# 4) ✅ 驗證：restore.sh 自動印筆數 + checksum，跟災難前基準比對
#    users_md5 / problems_md5 相同 = 內容逐筆一致（不只是數量對）
```

backend 靠 SQLAlchemy `pool_pre_ping=True` 自動換死連線 → pg 還原後**無需重啟** backend，下次請求自動接上。

## ⚠️ 踩到的真實陷阱：「抓最新」會還原到空備份

演練時 restore.sh 預設抓「最新」備份，結果還原失敗（`relation "users" does not exist`）。原因：

> **CronJob 在災難期間仍在跑** —— 步驟 1 砍掉 pg 後，CronJob 對「剛重建的空 pg」做了一次備份，產生一個 **393 bytes 的空 dump**。restore 抓「最新」正好抓到它。

對照備份大小一眼看穿：
```
4834 bytes  octest-pg-...081811Z.sql.gz   ← 好備份
...
 393 bytes  octest-pg-...084001Z.sql.gz   ← 災難後的空備份（最新！）
```

**正解**：災難復原要挑「**出事前最後一個好備份**」，用 `BACKUP_KEY` 指定，並用**備份大小 / checksum** 驗證，不能無腦抓最新。這就是「測過的 backup 才是 backup」的具體教訓。

## 結果

```
還原 octest-pg-...083512Z.sql.gz（出事前最後一個好備份）
users=8  problems=9  submissions=1
users_md5=6b3ee839...   == 災難前基準 ✅
problems_md5=810bbe55... == 災難前基準 ✅
```

## Phase 2.5 待辦

- aws-creds 臨時 STS → IRSA（pod 自動取短期憑證，免手動重刷）
- 備份保留策略（lifecycle rule：自動刪過期備份）
- 還原前自動跳過「異常小」的 dump（防呆）
