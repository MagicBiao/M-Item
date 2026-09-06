"""M-Item 后端入口。

开发：uvicorn app.main:app --reload --app-dir backend
生产：前端构建产物由本服务直接托管（单容器单端口）。
"""
from fastapi import APIRouter, Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.core.config import APP_NAME, APP_NAME_ZH, FILES_DIR, FRONTEND_DIST, VERSION
from app.core.database import Base, engine
from app.api import (
    auth, categories, images, items, locations, plans, records, settings, stats, tags, todos,
)
from app.api.deps import verify_auth

Base.metadata.create_all(bind=engine)

# 旧数据迁移：虚拟类型 buyout/subscription -> permanent/monthly（幂等）
from sqlalchemy import text  # noqa: E402

with engine.begin() as conn:
    conn.execute(text("UPDATE items SET virtual_type='permanent' WHERE virtual_type='buyout'"))
    conn.execute(text(
        "UPDATE items SET virtual_type='monthly', renew_cycle='month' WHERE virtual_type='subscription'"
    ))
    # images 表补充 is_system 列（旧库升级，幂等）
    cols = conn.execute(text("PRAGMA table_info(images)")).fetchall()
    if cols and not any(c[1] == "is_system" for c in cols):
        conn.execute(text("ALTER TABLE images ADD COLUMN is_system BOOLEAN DEFAULT 0"))

app = FastAPI(title=f"{APP_NAME} · {APP_NAME_ZH}", version=VERSION,
              docs_url="/api/docs", openapi_url="/api/openapi.json")

app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_credentials=False,
    allow_methods=["*"], allow_headers=["*"],
)

# /api/auth/* 不需要登录；其余 API 统一走 verify_auth
app.include_router(auth.router, prefix="/api")

api = APIRouter(prefix="/api", dependencies=[Depends(verify_auth)])
api.include_router(items.router)
api.include_router(categories.router)
api.include_router(tags.router)
api.include_router(locations.router)
api.include_router(records.router)
api.include_router(todos.router)
api.include_router(plans.router)
api.include_router(images.router)
api.include_router(settings.router)
api.include_router(stats.router)
app.include_router(api)

# 图床静态文件
app.mount("/files", StaticFiles(directory=FILES_DIR), name="files")


@app.get("/api/health")
def health():
    return {"app": APP_NAME, "name_zh": APP_NAME_ZH, "version": VERSION}


# ---- 前端静态托管（存在构建产物时）----
if FRONTEND_DIST.exists():
    assets = FRONTEND_DIST / "assets"
    if assets.exists():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith(("api/", "files/", "docs", "openapi.json")):
            raise HTTPException(404, "Not Found")
        candidate = FRONTEND_DIST / full_path
        if full_path and candidate.is_file():
            # 带 hash 的静态资源可长缓存；index.html 必须每次校验，避免发版后浏览器用旧页面
            if full_path.startswith("assets/"):
                return FileResponse(candidate)
            return FileResponse(candidate, headers={"Cache-Control": "no-cache"})
        return FileResponse(
            FRONTEND_DIST / "index.html", headers={"Cache-Control": "no-cache"})
