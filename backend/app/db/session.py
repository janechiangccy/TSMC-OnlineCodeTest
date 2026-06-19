import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# 從環境變數讀取資料庫連線資訊，並提供預設值
POSTGRES_USER = os.getenv("POSTGRES_USER", "octest")
POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD", "")  # nosec B105 – empty default; real credential must be injected via env var
POSTGRES_SERVER = os.getenv("POSTGRES_HOST", "pg")
POSTGRES_DB = os.getenv("POSTGRES_DB", "octest")

SQLALCHEMY_DATABASE_URL = (
    f"postgresql+psycopg://{POSTGRES_USER}:{POSTGRES_PASSWORD}@{POSTGRES_SERVER}/{POSTGRES_DB}"
)

# pool_pre_ping：每次取連線前先 ping，pod 重啟/網路抖造成的死連線自動換新（雲端/k8s 必備）
# pool_recycle：連線存活超過 300s 就回收，避免撈到被 DB/proxy idle-timeout 砍掉的連線
engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    pool_pre_ping=True,
    pool_recycle=300,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)