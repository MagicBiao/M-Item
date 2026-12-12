from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import DB_PATH


def _sqlite_pragmas(dbapi_conn, _record):
    """SQLite 默认关闭外键约束，逐连接开启（引擎重建后同样生效）。

    WAL + busy_timeout：Web 与 MCP 可能并发写，避免默认 rollback journal 下的
    "database is locked" 直接 500；WAL 允许读写并行。"""
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA foreign_keys=ON")
    cur.execute("PRAGMA journal_mode=WAL")
    cur.execute("PRAGMA busy_timeout=30000")
    cur.execute("PRAGMA synchronous=NORMAL")
    cur.close()


def _make_engine():
    eng = create_engine(
        f"sqlite:///{DB_PATH.as_posix()}",
        connect_args={"check_same_thread": False, "timeout": 30},
    )
    event.listen(eng, "connect", _sqlite_pragmas)
    return eng


engine = _make_engine()

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def reset_engine():
    """恢复备份后重建引擎，释放旧 SQLite 文件锁并指向新文件。"""
    global engine, SessionLocal
    engine.dispose()
    engine = _make_engine()
    SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
