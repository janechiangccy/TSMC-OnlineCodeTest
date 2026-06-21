# pg-backup —— Postgres 邏輯備份到 S3 的小工具 image（給 k8s CronJob 用）。
# 基底 postgres:16（自帶 pg_dump，版本與叢集 pg 對齊），再裝 awscli 上傳 S3。
FROM postgres:16-bookworm

# awscli 上傳 S3 用。--no-install-recommends 控制體積；清 apt cache。
RUN apt-get update \
 && apt-get install -y --no-install-recommends awscli \
 && rm -rf /var/lib/apt/lists/*

COPY backup.sh /usr/local/bin/backup.sh
COPY restore.sh /usr/local/bin/restore.sh
RUN chmod 0555 /usr/local/bin/backup.sh /usr/local/bin/restore.sh

# 預設跑備份；還原時用 `command: ["/usr/local/bin/restore.sh"]` 覆蓋（人工觸發）。
ENTRYPOINT ["/usr/local/bin/backup.sh"]
