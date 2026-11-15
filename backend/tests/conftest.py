"""pytest 配置：在导入 app 前把数据目录指到临时目录，避免触碰真实数据。"""
import os
import sys
import tempfile
from pathlib import Path

_BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_BACKEND))

_TMP_DATA = tempfile.mkdtemp(prefix="mitem-pytest-")
os.environ["MITEM_DATA_DIR"] = _TMP_DATA

import pytest  # noqa: E402


@pytest.fixture()
def db():
    """每个测试独立的会话：不 commit，测试结束回滚，互不影响。"""
    from app.core.database import Base, SessionLocal, engine
    Base.metadata.create_all(bind=engine)
    s = SessionLocal()
    try:
        yield s
        s.rollback()
    finally:
        s.close()
