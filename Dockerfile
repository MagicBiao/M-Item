# ---------- 前端构建 ----------
# 国内网络构建时可加：--build-arg NPM_REGISTRY=https://registry.npmmirror.com
FROM node:22-alpine AS frontend
ARG NPM_REGISTRY=https://registry.npmjs.org
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm config set registry $NPM_REGISTRY && \
    (npm ci --no-audit --no-fund 2>/dev/null || npm install --no-audit --no-fund)
COPY frontend/ ./
RUN npm run build

# ---------- 运行镜像 ----------
# 国内网络构建时可加：--build-arg PIP_INDEX=https://pypi.tuna.tsinghua.edu.cn/simple
FROM python:3.12-slim
ARG PIP_INDEX=https://pypi.org/simple
WORKDIR /app

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -i $PIP_INDEX -r requirements.txt

COPY backend/ ./backend/
COPY --from=frontend /app/frontend/dist ./frontend/dist

ENV MITEM_DATA_DIR=/data \
    MITEM_FRONTEND_DIST=/app/frontend/dist \
    TZ=Asia/Shanghai

# 数据目录由挂载卷提供，保持 root 运行以兼容 NAS bind-mount 权限（无特权进程暴露面有限：仅本服务）
VOLUME /data
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status == 200 else 1)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--app-dir", "backend"]
