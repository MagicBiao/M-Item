# 发布操作手册（v1.0 → GitHub + Docker Hub）

> 本手册列出所有需要**你本人操作**的步骤（涉及你的账号密码，AI 无法代劳），以及我已代为完成的准备。
> 逐条复制命令到终端（Git Bash / PowerShell 均可）执行即可。

## 我已完成的准备

- ✅ 数据备份：`backups/v1.0-20260906/`（数据库 + 图片）
- ✅ 测试数据已清空：`backend/data` 不再包含任何演示数据，且已被 `.gitignore` / `.dockerignore` 排除，**不会进入仓库和镜像**
- ✅ `LICENSE`（GPL-3.0 官方全文）
- ✅ `AI_DISCLOSURE.md`（AI 创作声明）+ README 声明区块
- ✅ Dockerfile / docker-compose.yml / .dockerignore（镜像不含数据，数据走挂载卷）

## 第一步：发布到 GitHub（约 3 分钟）

1. **配置 git 身份**（只需一次，替换成你的名字和邮箱；建议邮箱用 GitHub 的 noreply 邮箱以保护隐私）：

   ```bash
   cd /d/AI/Project/M-Item
   git config --global user.name "你的GitHub用户名"
   git config --global user.email "你的GitHub邮箱"
   ```

2. **登录 GitHub 后创建空仓库**：打开 <https://github.com/new>
   - Repository name：`M-Item`
   - 可见性：**Public**
   - **不要**勾选 "Add a README / .gitignore / license"（本地已有）
   - 点击 Create repository，记下仓库地址（形如 `https://github.com/你的用户名/M-Item.git`）

3. **提交并推送**（替换两处 `你的用户名`）：

   ```bash
   cd /d/AI/Project/M-Item
   git init
   git add .
   git status          # 确认列表里没有 backend/data、uvicorn.log 等
   git commit -m "M-Item v1.0：家庭物品管理系统（AI 辅助开发，声明见 AI_DISCLOSURE.md）"
   git branch -M main
   git tag v1.0.0
   git remote add origin https://github.com/你的用户名/M-Item.git
   git push -u origin main --tags
   ```

4. 打开仓库网页，确认 README 正常渲染、LICENSE 与 AI_DISCLOSURE.md 存在。

> 推送时弹出登录窗口：选 "Sign in with your browser" 用 GitHub 账号授权即可（Windows 凭据管理器会记住）。

## 第二步：发布到 Docker Hub（约 10 分钟 + 镜像上传时间）

1. **安装 Docker Desktop**：<https://www.docker.com/products/docker-desktop/>（Windows 需开启 WSL2，安装器默认会处理），启动它直到托盘图标显示运行中。

2. **注册 Docker Hub**：<https://hub.docker.com/signup>，记下用户名（下文替换 `你的DockerHub用户名`）。

3. **登录并构建推送**（在项目目录执行，替换 `你的DockerHub用户名`）：

   ```bash
   cd /d/AI/Project/M-Item
   docker login
   docker build -t 你的DockerHub用户名/m-item:1.0 -t 你的DockerHub用户名/m-item:latest .
   docker push 你的DockerHub用户名/m-item:1.0
   docker push 你的DockerHub用户名/m-item:latest
   ```

   构建是两阶段（node 编译前端 → python 运行），**不含任何测试数据**（`.dockerignore` 已排除 `backend/data`）。

4. 到 <https://hub.docker.com> → Repositories，确认 `m-item` 出现且含 `1.0` 与 `latest` 两个标签。

## 第三步：验证"快速部署"真的可用（强烈建议）

在任意空目录模拟 NAS 部署：

```bash
docker run -d --name m-item-test -p 8001:8000 \
  -v ./test-data:/data -e TZ=Asia/Shanghai \
  你的DockerHub用户名/m-item:1.0
```

浏览器打开 `http://localhost:8001`，应看到**空数据的初始化界面**（证明镜像干净）。验证后清理：

```bash
docker rm -f m-item-test && rm -rf test-data
```

## 以后发新版本

改代码 → 在 `backend/app/core/config.py` 里更新 `VERSION` → 更新 DESIGN.md 变更记录 →

```bash
git add . && git commit -m "v1.x：变更摘要" && git tag v1.x
git push --tags
docker build -t 你的DockerHub用户名/m-item:1.x -t 你的DockerHub用户名/m-item:latest .
docker push 你的DockerHub用户名/m-item:1.x --  # 以及 latest
```
