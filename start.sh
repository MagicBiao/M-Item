#!/usr/bin/env bash
# M-Item 一键启动（Linux / macOS / NAS）
cd "$(dirname "$0")"

# 首次运行：创建虚拟环境并安装后端依赖
if [ ! -d .venv ]; then
  echo "[M-Item] 首次运行：创建 Python 虚拟环境并安装依赖..."
  python3 -m venv .venv || exit 1
  .venv/bin/python -m pip install --quiet --upgrade pip
  .venv/bin/python -m pip install --quiet -r backend/requirements.txt || exit 1
fi

# 首次运行：构建前端（需要 Node.js 18+）
if [ ! -d frontend/dist ]; then
  echo "[M-Item] 首次运行：构建前端界面（需要 Node.js）..."
  (cd frontend && npm install --no-audit --no-fund && npm run build) || exit 1
fi

echo "[M-Item] 启动中：http://127.0.0.1:8000  （Ctrl+C 停止）"
( sleep 2; xdg-open http://127.0.0.1:8000 2>/dev/null || open http://127.0.0.1:8000 2>/dev/null ) &
exec .venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --app-dir backend
