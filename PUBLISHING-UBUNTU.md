# Ubuntu 22.04 构建并发布 Docker 镜像操作手册

> 在你的 Ubuntu 22.04.5 机器上，按顺序逐条执行。`你的DockerHub用户名` 替换成你自己的
> （如果与 GitHub 同名就是 `magicbiao`，Docker Hub 用户名必须全小写）。

## 第零步：把源码弄到 Ubuntu 上（二选一）

### 方式 A：从 GitHub 克隆（推荐，先确认 Windows 上已推送最新代码）

Windows 上确认已提交推送（含 `start.bat` 那次提交，首次推送需 `--force`）：

```cmd
cd /d D:\AI\Project\M-Item
git push -u origin main --force --tags
```

Ubuntu 上克隆：

```bash
git clone https://github.com/MagicBiao/M-Item.git && cd M-Item
ls start.bat Dockerfile    # 确认文件在，若 start.bat 不存在说明 GitHub 还不是最新
```

### 方式 B：直接从 Windows 打包传过去（GitHub 推不动时用）

Windows 的 Git Bash 里执行（已排除数据/依赖/构建产物）：

```bash
cd /d/AI/Project/M-Item
tar --exclude=backend/data --exclude=.venv --exclude=frontend/node_modules \
    --exclude=frontend/dist --exclude=backups --exclude=.git --exclude=data-test \
    -czf /d/m-item-src.tar.gz .
scp /d/m-item-src.tar.gz 你的Ubuntu用户名@Ubuntu的IP:~
```

Ubuntu 上解包：

```bash
mkdir -p ~/M-Item && tar -xzf ~/m-item-src.tar.gz -C ~/M-Item && cd ~/M-Item
```

## 第一步：安装 Docker（Ubuntu 22.04，只需一次）

```bash
curl -fsSL https://get.docker.com | sudo sh -s -- --mirror Aliyun
sudo usermod -aG docker $USER
```

然后**注销重新登录**（让 docker 组生效），验证：

```bash
docker --version        # 应显示 Docker version 27.x
docker run --rm hello-world
```

> hello-world 拉不动的话，配置国内镜像加速：
> ```bash
> sudo tee /etc/docker/daemon.json <<'EOF'
> { "registry-mirrors": ["https://docker.1ms.run", "https://docker.m.daocloud.io"] }
> EOF
> sudo systemctl restart docker
> ```

## 第二步：登录 Docker Hub

```bash
docker login -u 你的DockerHub用户名
```

## 第三步：构建镜像（约 3~8 分钟）

```bash
cd ~/M-Item
docker build -t 你的DockerHub用户名/m-item:1.0 -t 你的DockerHub用户名/m-item:latest .
```

国内网络拉取基础镜像或 npm/pip 卡住时，加换源参数重试：

```bash
docker build \
  --build-arg NPM_REGISTRY=https://registry.npmmirror.com \
  --build-arg PIP_INDEX=https://pypi.tuna.tsinghua.edu.cn/simple \
  -t 你的DockerHub用户名/m-item:1.0 -t 你的DockerHub用户名/m-item:latest .
```

> 构建过程**不包含任何测试数据**（.dockerignore 已排除 backend/data）。

## 第四步：本地验证镜像

```bash
docker run -d --name m-item-test -p 8001:8000 \
  -v /tmp/mitem-test:/data -e TZ=Asia/Shanghai \
  你的DockerHub用户名/m-item:1.0
sleep 5
curl http://127.0.0.1:8001/api/health     # 应返回 {"app":"M-Item",...}
```

浏览器开 `http://Ubuntu的IP:8001` 确认是**空数据初始化界面**，然后清理：

```bash
docker rm -f m-item-test && sudo rm -rf /tmp/mitem-test
```

## 第五步：推送到 Docker Hub

```bash
docker push 你的DockerHub用户名/m-item:1.0
docker push 你的DockerHub用户名/m-item:latest
```

到 <https://hub.docker.com> → Repositories 确认 `m-item` 有 `1.0` 和 `latest` 标签。

## 第六步：收尾（回到 Windows 告诉我）

1. 告诉我你的 Docker Hub 用户名，我把 README / PUBLISHING.md 里的占位符替换成真实镜像名并提交；
2. NAS 快速部署从此变成一条命令：

```bash
docker run -d --name m-item -p 8000:8000 \
  -v ./data:/data -e TZ=Asia/Shanghai --restart unless-stopped \
  你的DockerHub用户名/m-item:1.0
```

## 常见问题

| 现象 | 处理 |
|---|---|
| docker: permission denied | 没重新登录让 docker 组生效：`newgrp docker` 或注销重登 |
| npm install 卡住/失败 | 构建时加 `--build-arg NPM_REGISTRY=https://registry.npmmirror.com` |
| pip install 很慢 | 构建时加 `--build-arg PIP_INDEX=https://pypi.tuna.tsinghua.edu.cn/simple` |
| docker login 卡住 | Ctrl+C 后改用 token：Docker Hub → Account Settings → Personal access tokens 生成后当密码 |
| denied: requested access to the resource is denied（push 时） | 镜像名前缀与 docker login 的用户名不一致，重推：先 `docker tag` 成 `登录名/m-item:1.0` |
