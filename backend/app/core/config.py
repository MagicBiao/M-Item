"""全局配置：数据目录、数据库路径、图片目录等。

通过环境变量 MITEM_DATA_DIR 覆盖数据目录（Docker 内为 /data）。
"""
import os
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parents[2]

APP_NAME = "M-Item"
APP_NAME_ZH = "M物品管理系统"
VERSION = "1.2.0"

DATA_DIR = Path(os.environ.get("MITEM_DATA_DIR", str(_BACKEND_DIR / "data"))).resolve()
FILES_DIR = DATA_DIR / "files"          # 静态文件根（/files 映射到此目录）
IMAGES_DIR = FILES_DIR / "images"       # 图床存储目录
DB_PATH = DATA_DIR / "mitem.db"
FRONTEND_DIST = Path(
    os.environ.get("MITEM_FRONTEND_DIST", str(_BACKEND_DIR.parent / "frontend" / "dist"))
).resolve()

for _d in (DATA_DIR, FILES_DIR, IMAGES_DIR):
    _d.mkdir(parents=True, exist_ok=True)
