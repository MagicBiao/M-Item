# Docker Hub 发布教程：构建镜像并推送

> 本教程覆盖：账号准备 → 本地构建 → 多架构构建（NAS/ARM 必备）→ 推送 → 验证 → GitHub Actions 自动发布。
> 文中镜像名以 `magicbiao/m-item` 为例（Docker Hub 用户名**必须全小写**），请替换为你自己的用户名。
> Ubuntu 服务器上的 Docker 安装见 [PUBLISHING-UBUNTU.md](PUBLISHING-UBUNTU.md)。

## 0. 前置条件

| 需要 | 说明 |
|---|---|
| Docker | Windows/macOS 装 [Docker Desktop](https://www.docker.com/products/docker-desktop/)（Windows 需 WSL2）；Linux 装 Docker Engine 20.10+ |
| Docker Hub 账号 | <https://hub.docker.com/signup> 注册，记下用户名 |
| 本项目源码 | 含 `Dockerfile` 与 `.dockerignore` |

验证 Docker 可用：

```bash
docker --version
docker run --rm hello-world
```

## 1. 登录 Docker Hub

推荐用 **Access Token** 代替账号密码（可单独吊销、不暴露主密码）：

1. 打开 <https://hub.docker.com/settings/security> → New Access Token
2. 描述填 `m-item-publish`，权限选 **Read & Write**，生成并复制 token

```bash
docker login -u magicbiao
# Password: 粘贴刚才的 Access Token（输入不回显）
```

看到 `Login Succeeded` 即可。凭据会保存在本机凭据管理器中，之后无需重复登录。

## 2. 本地构建镜像

在项目根目录（含 `Dockerfile` 的目录）执行：

```bash
docker build -t magicbiao/m-item:1.1.0 -t magicbiao/m-item:latest .
```

构建过程说明：

- **两阶段构建**：第一阶段 `node:22-alpine` 编译前端（`npm ci` + `vite build`），第二阶段 `python:3.12-slim` 只拷贝构建产物与后端代码，镜像不含 node_modules 与源码工具链
- **不含任何用户数据**：`.dockerignore` 已排除 `backend/data`、`data`、日志、`.venv` 等；运行数据全部走挂载卷
- 国内网络构建慢时，用镜像源加速：

  ```bash
  docker build \
    --build-arg NPM_REGISTRY=https://registry.npmmirror.com \
    --build-arg PIP_INDEX=https://pypi.tuna.tsinghua.edu.cn/simple \
    -t magicbiao/m-item:1.1.0 -t magicbiao/m-item:latest .
  ```

构建完成后本地先跑一遍确认：

```bash
docker run --rm -p 8000:8000 magicbiao/m-item:latest
# 浏览器打开 http://localhost:8000，应看到空数据的初始化界面
# Ctrl+C 停止
```

## 3. 推送到 Docker Hub

```bash
docker push magicbiao/m-item:1.1.0
docker push magicbiao/m-item:latest
```

推送完成后到 <https://hub.docker.com/r/magicbiao/m-item/tags> 确认两个标签都在。

**标签策略建议**：

| 标签 | 用途 |
|---|---|
| `1.1.0` 等语义化版本 | 不可变快照，部署时固定版本便于回滚 |
| `latest` | 始终指向最新稳定版，README 快速开始使用 |
| `1.1`（可选） | 次版本浮动标签，`docker pull` 可拿到该系列最新补丁 |

> 首次推送会自动创建公开仓库。如需私有：Hub 网页 → Repository settings → Visibility。

## 4. 多架构构建（amd64 + arm64，NAS 用户必读）

普通 `docker build` 只产出**当前机器架构**的镜像：在 x86 电脑上构建的镜像无法在 ARM NAS（群晖部分型号、威联通 ARM、树莓派）上运行。用 `buildx` 一次构建多架构清单：

```bash
# 一次性准备：启用 buildx 构建器（Docker Desktop 自带，Linux 需 docker-buildx-plugin）
docker buildx create --name mitem-builder --use --bootstrap

# 构建并直接推送多架构镜像（--push 必须，多架构清单无法存本地 docker images）
docker buildx build \
  --platform linux/amd64,linux/arm64 \
  -t magicbiao/m-item:1.1.0 -t magicbiao/m-item:latest \
  --push .
```

国内网络可叠加第 2 节的 `--build-arg` 镜像源参数。构建时间约为单架构的 2 倍（ARM 侧走 QEMU 模拟）。

验证清单包含两种架构：

```bash
docker buildx imagetools inspect magicbiao/m-item:latest
# 输出中应同时出现 linux/amd64 与 linux/arm64
```

## 5. 部署验证（模拟真实 NAS 环境）

在任意**空目录**执行，验证镜像干净、数据落卷：

```bash
docker run -d --name m-item-test -p 8001:8000 \
  -v ./test-data:/data -e TZ=Asia/Shanghai \
  magicbiao/m-item:1.1.0

# 浏览器打开 http://localhost:8001 → 应为空数据界面
ls test-data            # 应出现 mitem.db 与 files/，证明数据在卷里
docker rm -f m-item-test && rm -rf test-data
```

## 6. 用 GitHub Actions 自动构建推送（推荐）

打 tag 即自动构建多架构镜像并推送，无需本地装 Docker。

**6.1 配置仓库 Secrets**：GitHub 仓库 → Settings → Secrets and variables → Actions：

| Secret | 值 |
|---|---|
| `DOCKERHUB_USERNAME` | 你的 Docker Hub 用户名（小写） |
| `DOCKERHUB_TOKEN` | 第 1 节创建的 Access Token |

**6.2 新增工作流** `.github/workflows/docker-publish.yml`：

```yaml
name: Docker Publish

on:
  push:
    tags: ["v*"]

jobs:
  publish:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - uses: docker/setup-qemu-action@v3
      - uses: docker/setup-buildx-action@v3

      - uses: docker/login-action@v3
        with:
          username: ${{ secrets.DOCKERHUB_USERNAME }}
          password: ${{ secrets.DOCKERHUB_TOKEN }}

      - name: 提取版本号
        id: meta
        run: echo "version=${GITHUB_REF_NAME#v}" >> "$GITHUB_OUTPUT"

      - uses: docker/build-push-action@v6
        with:
          context: .
          platforms: linux/amd64,linux/arm64
          push: true
          tags: |
            ${{ secrets.DOCKERHUB_USERNAME }}/m-item:${{ steps.meta.outputs.version }}
            ${{ secrets.DOCKERHUB_USERNAME }}/m-item:latest
          cache-from: type=gha
          cache-to: type=gha,mode=max
```

**6.3 触发**：

```bash
git tag v1.1.0 && git push origin v1.1.0
```

Actions 页面可看构建进度；完成后 Hub 上自动出现 `1.1.0` 与 `latest`。

## 7. 以后发新版本的完整流程

```bash
# 1) 改代码，更新 backend/app/core/config.py 的 VERSION 与 DESIGN.md 变更记录
# 2) 本地测试
python -m pytest backend/tests -q
# 3) 提交 + 打标签 + 推送（配置了第 6 节则镜像自动发布）
git add -A && git commit -m "v1.2.0：变更摘要"
git tag v1.2.0 && git push --tags
# 4) 未配置 CI 时手动构建推送（多架构）
docker buildx build --platform linux/amd64,linux/arm64 \
  -t magicbiao/m-item:1.2.0 -t magicbiao/m-item:latest --push .
```

## 8. 常见问题

| 现象 | 原因与解决 |
|---|---|
| `denied: requested access to the resource is denied` | 未登录或用户名拼错；`docker login` 后重试，确认镜像名前缀与登录账号一致 |
| `unauthorized: authentication required` | Token 过期或权限不足；重新生成 Read & Write 的 Access Token |
| NAS 上 `exec format error` | 镜像架构不匹配；按第 4 节构建多架构镜像 |
| 推送极慢 / 超时 | 国内网络问题；换网络环境，或用第 6 节让 GitHub Actions（海外 runner）代为构建推送 |
| 构建时 npm/pip 下载失败 | 加第 2 节的 `--build-arg` 国内镜像源 |
| 想确认镜像没带用户数据 | `docker run --rm -it magicbiao/m-item:latest ls /data` 应为空目录；或按第 5 节验证 |
| 镜像体积偏大 | 属正常（python slim + 前端产物约 200MB 量级）；两阶段构建已剔除 node_modules |

---

相关文档：[PUBLISHING.md](PUBLISHING.md)（GitHub 发布）· [PUBLISHING-UBUNTU.md](PUBLISHING-UBUNTU.md)（Ubuntu 环境准备）· [README.md](README.md)（部署使用）