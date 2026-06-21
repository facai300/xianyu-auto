# 闲鱼智能发布系统 (Xianyu AI Publisher)

基于 LLM 和浏览器自动化的闲鱼商品智能发布工具。用户通过 Telegram 发送商品描述，系统自动调用 AI 生成标题、价格、描述文案和商品展示图，并自动完成闲鱼平台的上架发布。

## 功能特性

- **🤖 AI 内容生成** — 对接 Gemini API，根据用户输入自动生成商品标题（20字内）、价格和商品描述（50-200字）
- **🎨 AI 图片生成** — 根据商品信息自动生成白色背景的商品展示图
- **📱 Telegram 远程控制** — 通过 Telegram Bot 进行发布操作，支持图片和文字混合输入、多轮内容积累后统一发布
- **🌐 浏览器自动化** — 使用 Playwright 驱动 Chromium 自动填写发布表单、上传图片、提交发布，支持 React 渲染页面的表单注入
- **🔐 自动登录检测** — 自动检测闲鱼登录状态，未登录时推送二维码到 Telegram，扫码后自动继续
- **♻️ 持久化登录** — 使用 Chrome 用户目录持久化登录态，无需重复扫码

## 架构

```
用户 (Telegram) → Telegram Bot → FastAPI Server → LLM (Gemini) → 内容生成
                                            ├── AI 图片生成 → 商品展示图
                                            └── Playwright → 闲鱼发布页面 → 自动上架
```

## 技术栈

| 组件 | 技术 |
|------|------|
| 语言 | Python 3.10+ |
| Web 框架 | FastAPI + uvicorn |
| 浏览器自动化 | Playwright (Chromium) |
| 消息平台 | python-telegram-bot 21.x |
| AI 接口 | Gemini API (文本生成 + 图像生成) |
| HTTP 客户端 | httpx |
| 配置管理 | configparser |
| 数据模型 | Pydantic v2 |
| 包管理 | Poetry |

## 快速开始

### 前置条件

- Python 3.10+
- Poetry
- Chromium 浏览器
- Telegram Bot Token（从 [@BotFather](https://t.me/BotFather) 获取）
- 可用的 WebAI 服务（运行于 `localhost:6969`，提供 `/gemini` 和 `/gemini-images` 接口）

### 安装

```bash
# 安装依赖
poetry install

# 安装 Playwright Chromium
poetry run playwright install chromium
```

### 配置

编辑 `config.conf`：

```ini
[Telegram]
bot_token = YOUR_BOT_TOKEN
channels = @your_channel

[Xianyu]
phone = YOUR_PHONE_NUMBER
```

### 运行

```bash
# 一键启动（含服务 + 浏览器）
chmod +x start.sh
./start.sh

# 或手动启动
poetry run python src/run.py --port 7979
```

服务默认监听 `http://localhost:7979`。

启动后，Telegram Bot 会自动开始监听消息。首次运行会自动打开浏览器跳转到闲鱼发布页，未登录时会将二维码推送至 Telegram，扫码即可。

### 停止

```bash
./stop.sh
```

## 使用方式

### 通过 Telegram

向配置的 Telegram 频道/群组发送消息：

| 命令 | 说明 |
|------|------|
| `发布` | 进入内容积累模式，后续消息会被暂存 |
| `发布 商品描述文字` | 直接发布，附带描述内容 |
| `结束` | 结束积累，触发 AI 生成并发布 |
| 文字/图片 | 积累模式下发送的内容会被暂存 |

**典型流程：**

1. 发送 `发布` 进入积累模式
2. 发送商品描述文字和图片素材
3. 发送 `结束` 触发 AI 生成并自动发布
4. 系统通过 Telegram 反馈发布结果

### 通过 REST API

```bash
# 查看状态
curl http://localhost:7979/xianyu/status

# 启动浏览器并登录
curl -X POST http://localhost:7979/xianyu/start

# 直接发布商品
curl -X POST http://localhost:7979/xianyu/publish \
  -H "Content-Type: application/json" \
  -d '{"title": "商品标题", "price": "99", "description": "商品描述", "images": ["/path/to/image.png"]}'

# 停止浏览器
curl -X POST http://localhost:7979/xianyu/stop
```

### API 文档

| 端点 | 方法 | 说明 |
|------|------|------|
| `/xianyu/status` | GET | 查询浏览器状态和登录状态 |
| `/xianyu/start` | POST | 启动浏览器并跳转到发布页 |
| `/xianyu/stop` | POST | 关闭浏览器 |
| `/xianyu/publish` | POST | 发布商品 |
| `/xianyu/screenshot` | GET | 获取浏览器截图（调试用） |

## 项目结构

```
├── config.conf              # 配置文件
├── pyproject.toml           # 项目依赖
├── start.sh                 # 启动脚本
├── stop.sh                  # 停止脚本
└── src/
    ├── run.py               # 入口文件
    ├── main.py              # FastAPI 应用初始化
    ├── config.py            # 配置加载
    ├── logger.py            # 日志配置
    ├── endpoints/
    │   └── xianyu.py        # API 路由 + AI 调用 + 发布编排
    ├── schemas/
    │   └── xianyu.py        # Pydantic 数据模型
    └── services/
        ├── xianyu_publisher.py   # Playwright 浏览器自动化
        └── telegram_monitor.py   # Telegram Bot 监听
```

## 依赖服务

本系统的 AI 能力依赖运行于 `http://localhost:6969` 的外部 WebAI 服务，需要提供以下接口：

| 接口 | 方法 | 说明 |
|------|------|------|
| `/gemini` | POST | 文本生成，用于商品信息生成 |
| `/gemini-images` | POST | 图像生成，用于商品展示图 |

## 注意事项

- 需要图形桌面环境（`DISPLAY` 变量），用于启动非 headless 浏览器
- 闲鱼平台可能会更新页面结构，若发布失败可查看浏览器截图调试
- 持久化配置文件 `config.conf` 包含敏感信息（Bot Token），已加入 `.gitignore`
- Chromium 用户数据目录 `xianyu_profile/` 保存登录态，已加入 `.gitignore`
