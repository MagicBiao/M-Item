<div align="center">

<img src="frontend/public/icons/icon-192.png" alt="M-Item logo" width="108" />

# M-Item

**管理花钱买的一切 —— 自托管的家庭物品与价值追踪系统**

实物资产 · 虚拟订阅 · 价值折旧 · 位置收纳 · 买卖记录 · AI 接入（MCP）

[![CI](https://github.com/MagicBiao/M-Item/actions/workflows/ci.yml/badge.svg)](https://github.com/MagicBiao/M-Item/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Vue](https://img.shields.io/badge/Vue%203-4FC08D?logo=vuedotjs&logoColor=white)](https://vuejs.org/)
[![Docker](https://img.shields.io/badge/Docker-2496ED?logo=docker&logoColor=white)](https://hub.docker.com/r/magicbiao/m-item)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE)

[快速开始](#-快速开始) · [功能特性](#-功能特性) · [界面预览](#-界面预览) · [部署文档](#-部署与文档) · [参与贡献](#-参与贡献)

</div>

---

M-Item 是一个为家庭与个人设计的**自托管物品管理系统**：从一台电脑、一把键盘，到一份会员订阅、一枚激活码，每一件"花钱买的东西"都值得被记录。它追踪物品的**当前价值与折旧曲线**、收纳位置、保修与序列号、买卖流水，并在订阅到期前提醒你。

单容器部署、SQLite 单文件存储、移动端 PWA 支持 —— 一条 Docker 命令即可在 NAS 或服务器上拥有完全属于自己的资产台账。

## ✨ 功能特性

| | |
|---|---|
| 📦 **物品台账** | 树状分类、彩色标签、八种状态流转、主/子物品（整机与配件）、型号/SN 码与保修期管理 |
| 💰 **价格与计价** | 价格 − 优惠 − 返利 + 到付运费 = 最终价（可留空自动算）；日均折旧 / 按次摊销两种计价口径 |
| 📈 **价值记录** | 时间 + 内容 + 价格的价值流水（闲鱼市场价、出闲鱼、送人等）；当前价值取最新一条，价格后括号显示相对最终价的涨跌（涨红跌绿） |
| 🔁 **订阅管理** | 永久 / 单次 / 包月 / 包年四类虚拟物品，充值自动汇总成本，到期与续费提前提醒 |
| 📍 **位置收纳** | 家 → 房间 → 货架 → 盒子的树状位置，自动编号（如 `1-2-1`），位置配图找物更快 |
| 🖼️ **内置图床** | 上传自动压缩为 WebP、提取 EXIF 拍摄日期、生成缩略图；凭证发票归档；孤儿图片一键清理 |
| 📋 **待办清单** | 想要/待办两类清单，关联物品一键跳转 |
| 🤖 **AI 接入（MCP）** | 内置 MCP 服务（Streamable HTTP），AI 客户端可查询、新增、修改、挂靠物品并记录买卖流水；令牌可在设置页管理与重置 |
| 📱 **全端体验** | 响应式布局 + PWA，手机添加到主屏幕即如原生 App；深色模式与多主题色 |
| 🔒 **安全与数据** | 可选密码保护（PBKDF2 哈希 + 登录限速）、MCP 长期令牌、数据库一致性备份与恢复、恢复前自动快照 |

## 📸 界面预览

<div align="center">

![总览](docs/screenshots/dashboard.png)

</div>

| 物品列表 | 虚拟物品 |
|:---:|:---:|
| ![物品列表](docs/screenshots/items.png) | ![虚拟物品](docs/screenshots/virtual.png) |

<details>
<summary><b>物品详情：价值走势与四类记录</b></summary>

![物品详情](docs/screenshots/item-detail.png)

</details>

## 🚀 快速开始

### 方式一：Docker（推荐，NAS / 服务器）

```bash
docker run -d --name m-item -p 8000:8000 \
  -v ./data:/data -e TZ=Asia/Shanghai \
  --restart unless-stopped \
  magicbiao/m-item:latest
```

打开 `http://localhost:8000`（NAS 则为 `http://NAS_IP:8000`）即可使用。

或使用 Docker Compose：

```yaml
services:
  m-item:
    image: magicbiao/m-item:latest
    container_name: m-item
    ports: ["8000:8000"]
    volumes: ["./data:/data"]
    environment: [TZ=Asia/Shanghai]
    restart: unless-stopped
```

> 镜像不含任何用户数据，全部数据仅存在于挂载的 `data/` 卷中；支持 amd64 / arm64。

### 方式二：源码一键启动

```bash
# Windows：双击 start.bat
# Linux / macOS / NAS：
./start.sh
```

首次运行自动创建虚拟环境、安装依赖并构建前端，之后每次启动秒开。

### 方式三：开发模式

```bash
# 后端（Python 3.12+）
cd backend && pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# 前端（Node 18+，另开终端，已代理 /api 与 /files）
cd frontend && npm install && npm run dev   # http://localhost:5173
```

## 🤖 AI 接入（MCP）

服务内置 [MCP](https://modelcontextprotocol.io) 端点（Streamable HTTP，与 Web 同端口，无需额外进程）：

| 项目 | 值 |
|---|---|
| 端点 | `http://<主机>:8000/mcp` |
| 鉴权 | 请求头 `Authorization: Bearer <令牌>` |
| 令牌 | 设置页「AI 接入（MCP）」查看 / 复制 / 重置，可临时关闭服务 |

支持 Streamable HTTP 的客户端（Claude Desktop、DSH、Cursor 等）配置示例：

```json
{
  "mcpServers": {
    "m-item": {
      "type": "streamableHttp",
      "url": "http://192.168.1.10:8000/mcp",
      "headers": { "Authorization": "Bearer <令牌>" }
    }
  }
}
```

可用工具 21 个：物品查询/新增/修改/删除、状态变更、挂靠与解除、充值记录、价值记录（含原售出）、分类/位置/标签、待办、总览统计。工具与 Web API 共用同一套业务规则（子物品状态锁、售出级联、最终价与价值口径完全一致）。

## 💾 数据与备份

| 内容 | 位置 |
|---|---|
| SQLite 数据库 | `data/mitem.db` |
| 图片与凭证 | `data/files/images/年/月/` |
| 恢复前自动快照 | `data/backups/`（保留最近 5 份） |

设置页支持一键下载一致性备份与校验恢复；整体迁移只需打包 `data/` 目录。**请定期备份。**

## 📚 部署与文档

- [DESIGN.md](DESIGN.md) — 架构设计、数据模型与业务规则
- [PUBLISHING-DOCKERHUB.md](PUBLISHING-DOCKERHUB.md) — Docker 镜像构建与发布到 Docker Hub 的完整教程
- [PUBLISHING.md](PUBLISHING.md) — GitHub 仓库发布流程
- [PUBLISHING-UBUNTU.md](PUBLISHING-UBUNTU.md) — Ubuntu 服务器构建手册
- 交互式 API 文档：启动后访问 `/api/docs`

## 🧪 测试

```bash
# 单元测试：价值计算 / 级联规则 / 安全机制 / MCP（64 项，无需启动服务）
cd backend && pip install -r requirements-dev.txt
python -m pytest tests/ -q

# 端到端冒烟：155 项断言覆盖核心链路（建议对干净实例运行）
python scripts/smoke_test.py [BASE_URL]

# 演示数据填充（仅本地体验）
python scripts/seed_demo.py [BASE_URL]
```

## 🤝 参与贡献

欢迎 Issue 与 Pull Request。提交前请确保单元测试与冒烟测试通过；CI 会在每次推送时自动运行后端测试与前端构建。

## 📄 许可证

本项目基于 [GPL-3.0](LICENSE) 开源：衍生项目须以相同协议开源。

按 GPL-3.0 第 15/16 条，本程序不提供任何担保；使用即表示你理解并同意自行承担数据风险 —— **请养成定期备份的习惯**。

<div align="center">

**M-Item** · 让每一件物品都有迹可循

</div>