"""M-Item 后端入口。

开发：uvicorn app.main:app --reload --app-dir backend
生产：前端构建产物由本服务直接托管（单容器单端口）。
MCP：/mcp 为 AI 接入端点（Streamable HTTP），与 Web 同端口，令牌见设置页。
"""
import logging
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from app.core.config import APP_NAME, APP_NAME_ZH, FILES_DIR, FRONTEND_DIST, VERSION
from app.core.database import Base, SessionLocal, engine, get_db
from app.core.migrations import run_migrations
from app.api import (
    auth, categories, images, items, locations, records, settings, stats, tags, todos,
)
from app.api.deps import check_request_auth, verify_auth
from app.mcp_server import build_mcp_routes, mcp_lifespan
from app.services.settings import ensure_mcp_token

# 应用日志（登录/改密/备份恢复/上传清理等关键事件，NAS 上 docker logs 可见）
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

Base.metadata.create_all(bind=engine)
run_migrations(engine)  # 旧数据迁移（幂等，启动与恢复备份后统一走这里）

# 启动即确保 MCP 令牌存在：端点从第一秒起就要求鉴权，不依赖用户先打开设置页
with SessionLocal() as _seed_db:
    ensure_mcp_token(_seed_db)
    _seed_db.commit()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # MCP 会话管理器随应用启动/关闭（挂载的 ASGI 子应用不会自动收到 lifespan 事件）
    async with mcp_lifespan():
        yield


app = FastAPI(title=f"{APP_NAME} · {APP_NAME_ZH}", version=VERSION, lifespan=lifespan,
              docs_url="/api/docs", openapi_url="/api/openapi.json")

# MCP 端点优先匹配（独立 ASGI 应用 + 自己的长期令牌鉴权，不走 /api 登录态）
for _mcp_route in build_mcp_routes():
    app.router.routes.insert(0, _mcp_route)

# 不挂 CORS 中间件：本服务与前端同源部署（生产同一端口，开发走 vite 代理），
# 默认仅允许同源访问，任意网站无法借用户浏览器跨域调用本机 API。

# /api/auth/* 不需要登录；其余 API 统一走 verify_auth
app.include_router(auth.router, prefix="/api")

api = APIRouter(prefix="/api", dependencies=[Depends(verify_auth)])
api.include_router(items.router)
api.include_router(categories.router)
api.include_router(tags.router)
api.include_router(locations.router)
api.include_router(records.router)
api.include_router(todos.router)
api.include_router(images.router)
api.include_router(settings.router)
api.include_router(stats.router)
app.include_router(api)


@app.get("/api/health")
def health():
    return {"app": APP_NAME, "name_zh": APP_NAME_ZH, "version": VERSION}


# ---- 图床静态文件（受密码保护；?token= 供 <img>/<a> 标签使用）----
@app.get("/files/{file_path:path}", include_in_schema=False)
def files(file_path: str, request: Request, token: str | None = None,
          db: Session = Depends(get_db)):
    check_request_auth(request, db, query_token=token)
    root = FILES_DIR.resolve()
    candidate = (root / file_path).resolve()
    # 路径约束：禁止 ../ 逃出图床目录
    if not candidate.is_relative_to(root) or not candidate.is_file():
        raise HTTPException(404, "Not Found")
    return FileResponse(candidate)


# ---- 前端静态托管（存在构建产物时）----
if FRONTEND_DIST.exists():
    assets = FRONTEND_DIST / "assets"
    if assets.exists():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith(("api/", "files/", "docs", "openapi.json")):
            raise HTTPException(404, "Not Found")
        # 路径约束：resolve 后必须仍在 dist 目录内，防止 ../ 与编码变体穿越（穿越请求直接 404）
        if full_path:
            candidate = (FRONTEND_DIST / full_path).resolve()
            if not candidate.is_relative_to(FRONTEND_DIST):
                raise HTTPException(404, "Not Found")
            if candidate.is_file():
                # 带 hash 的静态资源可长缓存；index.html 必须每次校验，避免发版后浏览器用旧页面
                if full_path.startswith("assets/"):
                    return FileResponse(candidate)
                return FileResponse(candidate, headers={"Cache-Control": "no-cache"})
        return FileResponse(
            FRONTEND_DIST / "index.html", headers={"Cache-Control": "no-cache"})
