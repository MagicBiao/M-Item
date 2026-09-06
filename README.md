# M-Item · M物品管理系统

家庭物品管理系统：管理花钱买的一切 —— **实物**（电脑、工具、家电）和**虚拟物品**（激活码、Token、VIP 会员），支持分类、位置、价值追踪、价值记录、买卖记录、待办与计划。

> 🤖 **AI 创作声明**：本项目全部功能代码由 AI（ZCode 编码代理 + GLM 大模型）在人类需求驱动与逐项验收下编写，详见 [AI_DISCLOSURE.md](AI_DISCLOSURE.md)。

![Python](https://img.shields.io/badge/Python-3.12+-3776AB) ![FastAPI](https://img.shields.io/badge/FastAPI-latest-009688) ![Vue](https://img.shields.io/badge/Vue-3-4FC08D) ![Docker](https://img.shields.io/badge/Docker-ready-2496ED) ![License](https://img.shields.io/badge/License-GPL--3.0-blue)

## 功能一览

- 📦 **物品管理**：树状分类（唯一归属）、彩色气泡标签（含隐藏标签）、七种状态（在用/闲置/借出/停用/故障/报废/售出）、主/子物品（电脑里的配件）、SN 码与保修期
- 💰 **价值追踪**：三种计价方式（不计算 / 按日均到不可用为止 / 按次）；**价值记录**功能——手动确定某时间的价值并备注变动原因，价值计算自动采用最新记录；购买记录支持平台/账号/优惠/返利/e卡/到付/运费，最终价自动算可手改；售出记录支持抽成/到手刀退款/纠纷标记
- 🔁 **虚拟物品**：永久 / 单次（到期提醒）/ 包月（按月提醒）/ 包年（按年提醒）四种类型，仅在"在用"状态提醒；充值记录自动汇总总成本
- 📍 **位置管理**：树状（家 → 书房 → 货架 → 盒子），唯一编号自动生成（如 `1-2-1`），可配位置图片
- 📝 **待办**：清单可关联物品一键跳转改状态
- 📋 **计划**：任务清单 + markdown 正文 + 关联物品 + 收支得失小计（如给朋友的装机计划）
- 🖼 **图床管理**：上传自动压缩统一格式（WebP）、提取拍摄日期、缩略图；分类图标自动裁 256px 方形；**系统图片保护**（不可删除、不参与清理）；未使用图片一键清理
- 📱 **移动端**：响应式 + PWA，手机"添加到主屏幕"即可像 App 使用
- 🌙 深色模式 / 🎨 多主题色 / 🔒 可选密码保护 / 💾 数据库备份下载与恢复

## 界面预览

**总览**：资产统计、物品价值排行、分类价值图表、续费/到期提醒、最近动态
![总览](docs/screenshots/dashboard.png)

**物品列表**：分类/状态/位置/标签多维筛选，卡片与表格双视图，批量操作
![物品列表](docs/screenshots/items.png)

**物品详情**：价值走势折线图、价值/购买/售出/使用四类记录，图片与凭证管理
![物品详情](docs/screenshots/item-detail.png)

**虚拟物品**：永久/单次/包月/包年四种类型，月均/次均花费一目了然
![虚拟物品](docs/screenshots/virtual.png)

## 快速运行与部署

### 方式一：本地一键运行（源码）

源码目录下执行一键启动脚本，首次运行自动创建虚拟环境、安装依赖并构建前端，之后每次双击即起：

```cmd
start.bat
```

启动后自动打开 `http://127.0.0.1:8000`，数据保存在 `backend/data`。Linux / macOS / NAS 用 `start.sh`。

### 方式二：Docker 部署（NAS / 服务器推荐）

已发布镜像，NAS / 服务器一条命令即可运行（数据全部落在 `./data` 目录）：

```bash
docker run -d --name m-item -p 8000:8000 \
  -v ./data:/data -e TZ=Asia/Shanghai \
  --restart unless-stopped \
  <你的DockerHub用户名>/m-item:1.0
```

或使用 docker-compose（新建 `docker-compose.yml`）：

```yaml
services:
  m-item:
    image: <你的DockerHub用户名>/m-item:1.0
    container_name: m-item
    ports: ["8000:8000"]
    volumes: ["./data:/data"]
    environment: [TZ=Asia/Shanghai]
    restart: unless-stopped
```

访问 `http://NAS的IP:8000` 即可。**镜像本身不含任何用户数据**，所有数据只存在挂载的 `data/` 卷里。

## 从源码运行

```bash
# 后端（Python 3.12+）
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# 前端（Node 18+，另开终端；开发模式已代理到 8000）
cd frontend
npm install
npm run dev        # http://localhost:5173
```

生产模式 `npm run build` 后由后端直接托管（访问 8000 端口即为完整站点）。

## 数据与备份

| 内容 | 位置 |
|---|---|
| SQLite 数据库 | `data/mitem.db` |
| 图片文件 | `data/files/images/年/月/` |

设置页可一键下载/恢复数据库备份；整体迁移只需打包 `data/` 目录。**请定期备份**。

## 文档

- [DESIGN.md](DESIGN.md)：界面设计决策、数据模型、业务规则、图片管线、版本变更记录
- [AI_DISCLOSURE.md](AI_DISCLOSURE.md)：AI 创作声明（必读）
- API 文档：启动后访问 `/api/docs`

## 测试

```bash
# 启动后端后运行冒烟测试（134 项断言，会读写数据库，建议用干净实例）
python scripts/smoke_test.py [BASE_URL]

# 可选：填充演示数据（仅本地体验用）
python scripts/seed_demo.py
```

## 协议与声明

- 代码以 [GPL-3.0](LICENSE) 协议开源：任何衍生项目须同样以 GPL-3.0 开源
- 本项目由 AI 深度参与创作，[AI 创作声明](AI_DISCLOSURE.md) 为发布与使用的明确披露
- 按 GPL-3.0 第 15/16 条，本程序不提供任何担保；**请养成定期备份的习惯**
