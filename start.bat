@echo off
cd /d %~dp0
title M-Item

if not exist .venv (
  echo [M-Item] 首次运行：创建 Python 虚拟环境并安装依赖（需要几分钟）...
  python -m venv .venv || goto :error
  .venv\Scripts\python -m pip install --quiet --upgrade pip
  .venv\Scripts\python -m pip install --quiet -r backend\requirements.txt || goto :error
)

if not exist frontend\dist (
  echo [M-Item] 首次运行：构建前端界面（需要 Node.js 18+）...
  pushd frontend
  call npm install --no-audit --no-fund || goto :error
  call npm run build || goto :error
  popd
)

echo [M-Item] 启动中：http://127.0.0.1:8000  （关闭本窗口或按 Ctrl+C 停止服务）
start "" http://127.0.0.1:8000
.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --app-dir backend
goto :eof

:error
echo [M-Item] 启动失败，请检查上方报错（Python / Node.js 是否已安装）。
pause
