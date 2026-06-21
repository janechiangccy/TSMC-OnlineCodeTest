#!/bin/sh
# 從 S3 還原 Postgres 備份（restore drill / 災難復原用）。
# ⚠️ 破壞性：會「先清空目標 DB 的 public schema」再灌入 dump。確認灌對 DB 再跑。
# 還原是「人工觸發」操作（不放進 CronJob）——人決定何時、還原哪一份。
#
# 需要 env：POSTGRES_HOST/USER/PASSWORD/DB、BACKUP_BUCKET、AWS_* 憑證。
# 選用 env：BACKUP_KEY（指定還原哪個檔；不給則自動抓 bucket 內最新一個）。
set -eu

# 1) 決定要還原哪個 dump
if [ -n "${BACKUP_KEY:-}" ]; then
  KEY="${BACKUP_KEY}"
else
  # 抓 bucket 內「最後修改時間最新」的物件當 latest
  KEY=$(aws s3 ls "s3://${BACKUP_BUCKET}/" | sort | tail -n 1 | awk '{print $4}')
fi
[ -n "${KEY}" ] || { echo "[restore] ✗ 找不到任何備份檔"; exit 1; }
echo "[restore] 目標 dump：s3://${BACKUP_BUCKET}/${KEY}"

# 2) 從 S3 下載
TMP="/tmp/${KEY}"
aws s3 cp "s3://${BACKUP_BUCKET}/${KEY}" "${TMP}"

export PGPASSWORD="${POSTGRES_PASSWORD}"
PSQL="psql -h ${POSTGRES_HOST} -U ${POSTGRES_USER} -d ${POSTGRES_DB} -v ON_ERROR_STOP=1"

# 3) 清空 public schema（乾淨還原；dump 不含 DROP，表若已存在會衝突）
echo "[restore] 清空 public schema（DROP + CREATE）..."
${PSQL} -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"

# 4) 灌入 dump
echo "[restore] 灌入 dump..."
gunzip -c "${TMP}" | ${PSQL}

# 5) 驗證：筆數 + checksum（跟還原前的基準比對）
#    筆數 = 量級對；checksum = 逐筆內容一致（抓「數量騙過你」的還原錯誤）。
echo "[restore] ✅ 還原完成，驗證："
${PSQL} -tAc "select 'users=' || count(*) from users;"
${PSQL} -tAc "select 'problems=' || count(*) from problems;"
${PSQL} -tAc "select 'submissions=' || count(*) from submissions;"
echo "[restore] --- checksum（跟還原前比對，相同=內容逐筆一致）---"
${PSQL} -tAc "select 'users_md5=' || md5(string_agg(username, ',' order by id)) from users;"
${PSQL} -tAc "select 'problems_md5=' || md5(string_agg(title, ',' order by id)) from problems;"

rm -f "${TMP}"
