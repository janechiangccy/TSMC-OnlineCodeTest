from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool

from alembic import context

# app/models/__init__.py 匯入了 Base 與全部 model，import 它就讓 Base.metadata 包含所有表，
# autogenerate 才不會誤判「這些表該被刪掉」。
from app.db.base import Base
import app.models  # noqa: F401  觸發所有 model 註冊到 Base.metadata
from app.db.session import SQLALCHEMY_DATABASE_URL

config = context.config

# 連線字串用 app 的（從環境變數組出），不寫死在 alembic.ini
config.set_main_option("sqlalchemy.url", SQLALCHEMY_DATABASE_URL)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """離線模式：只產生 SQL，不連 DB（alembic upgrade --sql 用）。"""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,             # 偵測欄位型別變更
        compare_server_default=True,   # 偵測 server default 變更
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """線上模式：實際連 DB 套用 migration（一般 upgrade head 走這）。"""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
