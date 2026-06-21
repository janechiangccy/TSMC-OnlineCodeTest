#!/bin/sh
# Postgres 邏輯備份 → gzip → 上傳 S3。給 k8s CronJob 跑。
# 需要 env：POSTGRES_HOST/USER/PASSWORD/DB（pg 連線）、BACKUP_BUCKET、AWS_* 憑證。
set -eu

TS=$(date -u +%Y%m%d-%H%M%SZ)
FILE="octest-pg-${TS}.sql.gz"
TMP="/tmp/${FILE}"

echo "[backup] pg_dump ${POSTGRES_DB}@${POSTGRES_HOST} → ${FILE}"
# pg_dump 整個 DB → gzip 壓縮。PGPASSWORD 讓 pg_dump 免互動輸入密碼。
PGPASSWORD="${POSTGRES_PASSWORD}" pg_dump \
  -h "${POSTGRES_HOST}" -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" \
  | gzip > "${TMP}"

SIZE=$(wc -c < "${TMP}")
echo "[backup] dump 完成，大小 ${SIZE} bytes，上傳 s3://${BACKUP_BUCKET}/${FILE}"
aws s3 cp "${TMP}" "s3://${BACKUP_BUCKET}/${FILE}"

echo "[backup] ✅ 完成：s3://${BACKUP_BUCKET}/${FILE}"
rm -f "${TMP}"
