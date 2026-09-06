# ---------- 前端构建 ----------
# 国内网络构建时可加：--build-arg NPM_REGISTRY=https://registry.npmmirror.com
FROM node:22-alpine AS frontend
ARG NPM_REGISTRY=https://registry.npmjs.org
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm config set registry $NPM_REGISTRY && npm install --no-audit --no-fund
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

VOLUME /data
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--app-dir", "backend"]
