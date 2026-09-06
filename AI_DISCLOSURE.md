# AI 创作声明 / AI-Generated Content Disclosure

> 本项目由人工智能（AI）深度参与开发。为符合各平台对 AI 生成内容的披露要求，并尊重使用者的知情权，特此明确声明。

## 一、AI 参与范围 / Scope of AI Involvement

| 内容 | 生成方式 |
|---|---|
| 全部后端代码（Python / FastAPI） | AI 生成，人类审核调试 |
| 全部前端代码（Vue 3 / TypeScript 风格的 SFC） | AI 生成，人类审核调试 |
| 全部界面设计与交互方案 | AI 提出、人类确认修改 |
| 文档（README / DESIGN.md / 本声明） | AI 生成，人类审核确认 |
| 应用图标（favicon / PWA 图标） | AI 生成的脚本绘制 |
| 开源协议文本（GPL-3.0） | 自由软件基金会官方文本，非本项目创作 |

**本项目 100% 的功能代码由 AI（大型语言模型）编写**，无第三方开源代码复制（所依赖的第三方库均通过包管理器以各自的开源协议引入，见下方依赖清单）。

## 二、人机分工 / Human vs AI Roles

- **人类（项目所有者）**：提出全部需求与设计意见、逐项验收功能、决定发布时机与发布渠道；对项目承担最终责任。
- **AI（ZCode 编码代理，GLM 大模型）**：架构设计、代码编写、测试脚本编写、缺陷修复、文档撰写。
- 每一轮功能均经过 AI 编写的自动化冒烟测试（`scripts/smoke_test.py`，134+ 项断言）与浏览器实际操作验证，由人类确认后合入。

## 三、数据与隐私 / Data & Privacy

- 本项目为**纯本地部署**：不采集、不上传任何用户数据，无遥测、无第三方统计。
- 所有数据（SQLite 数据库 + 图片文件）仅存储在部署设备的 `data/` 目录中。
- 使用本项目产生的任何数据风险由使用者自行承担（见免责声明）。

## 四、免责声明 / Disclaimer

本程序按"现状"提供，不附带任何明示或默示的担保。无论何种原因（含 AI 生成代码的潜在缺陷）导致的数据丢失或损失，请以**定期备份**（设置页可一键下载备份）作为唯一可靠的安全措施。依据 GPL-3.0 协议第 15、16 条，作者不承担质保与损害赔偿责任。

## 五、依赖清单 / Third-Party Dependencies

后端：FastAPI（BSD-3）、SQLAlchemy（MIT）、Pydantic（MIT）、Pillow（HPND）、Uvicorn（BSD-3）
前端：Vue 3（MIT）、Element Plus（MIT）、ECharts（Apache-2.0）、Pinia / Vue Router / Axios（MIT）、marked（MIT）
构建：Vite（MIT）、Vue SDK（MIT）；运行时：Python 3.12+、Node.js 18+

各依赖以其自身协议分发，本项目与之无冲突（GPL-3.0 兼容上述全部协议）。
