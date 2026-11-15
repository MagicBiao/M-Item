# 发布到 GitHub 操作手册

> 逐条复制命令到终端（Git Bash / PowerShell 均可）执行。
> Docker 镜像的构建与发布见 [PUBLISHING-DOCKERHUB.md](PUBLISHING-DOCKERHUB.md)。

## 发布前检查

- ✅ `LICENSE`（GPL-3.0 官方全文）
- ✅ `.gitignore` / `.dockerignore` 已排除运行数据、日志、虚拟环境、构建产物与内部审阅文档
- ✅ `backend/data`、`data-test*/` 等测试数据不会进入仓库
- ✅ 单元测试与冒烟测试通过：`python -m pytest backend/tests -q`、`python scripts/smoke_test.py`

## 第一步：提交并推送

仓库已关联远程 `https://github.com/MagicBiao/M-Item.git`（如换仓库见文末）。

```bash
cd /d/AI/Project/M-Item

git status                  # 确认列表中没有 data/、*.log、.venv、backups 等
git add -A
git status                  # 再次确认暂存内容干净
git commit -m "v1.1：安全加固、价值计算归一、单元测试与 CI、界面与文档更新"
git tag v1.1.0
git push -u origin main --tags
```

> 推送时弹出登录窗口：选 "Sign in with your browser" 用 GitHub 账号授权即可（Windows 凭据管理器会记住）。

## 第二步：网页确认

打开 <https://github.com/MagicBiao/M-Item>：

1. README 正常渲染：徽章、截图、表格无破图
2. `LICENSE` 存在，仓库右侧显示 GPL-3.0
3. Actions 标签页中 CI 工作流运行通过（后端测试 + 前端构建）
4. Releases：基于 `v1.1.0` 标签创建 Release，粘贴变更摘要

## 以后发新版本

1. 更新 `backend/app/core/config.py` 的 `VERSION`
2. 更新 `DESIGN.md` 变更记录
3. 提交、打标签、推送：

   ```bash
   git add -A && git commit -m "v1.x：变更摘要"
   git tag v1.x.0 && git push --tags
   ```

4. 按 [PUBLISHING-DOCKERHUB.md](PUBLISHING-DOCKERHUB.md) 构建并推送同版本镜像

## 附：换一个 GitHub 仓库

```bash
git remote set-url origin https://github.com/<你的用户名>/<仓库名>.git
git push -u origin main --tags
```

新建仓库时**不要**勾选 "Add a README / .gitignore / license"（本地已有）。