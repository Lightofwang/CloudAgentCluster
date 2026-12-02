# CallDesk — 语音预约与工单调度台：项目规格

## 1. 项目概述

CallDesk 是一个面向小商家（诊所、维修、理发、咨询类门店）的电话语音 AI 智能体工作台，参赛赛道为 Twilio Voice AI Hackathon 的 Track 1: The Voice AI Agent。来电者拨打 Twilio 号码后，智能体通过 Twilio Conversation Relay 实时接听、理解意图、调用业务工具（查空档、预约、改期、查工单状态、转人工），并把整通电话的转写、意图、工具调用与结果同步到一个可视化 Web 控制台，店主可以在控制台里回看每一通电话、手动接管、调整话术与营业规则。

本项目采用 Python FastAPI 后端 + 原生 HTML/CSS/JS 前端，本地运行零付费 API 密钥：默认使用内置规则对话引擎完成演示闭环；接入真实 Twilio 号码与可选 LLM 时，只需在环境变量中填入凭据，代码路径不变。这一设计保证评委在没有 Twilio 账号时也能在浏览器里完整体验一通“模拟来电”，同时满足官方对真实 Twilio 语音栈的要求。

## 2. 核心功能

- **实时语音通话（Twilio Conversation Relay）**：后端提供 TwiML 入口与 WebSocket 事件处理，接收 `setup`、`prompt`、`dtmf`、`interrupt` 等事件，返回 `text`、`play`、`sendDigits`、`end` 等指令，支持打断（barge-in）与轮次管理。
- **对话大脑（零付费默认）**：内置规则 + 状态机对话引擎，覆盖预约、改期、取消、查状态、营业时间、转人工六类意图；可选接入 OpenAI / Anthropic / Gemini（通过环境变量切换，未配置时自动回落到规则引擎，绝不报错）。
- **业务工具层**：`check_availability`、`book_appointment`、`reschedule_appointment`、`cancel_appointment`、`lookup_ticket`、`escalate_to_human` 六个工具，全部基于本地 SQLite 数据，带幂等键与冲突检测。
- **模拟来电控制台**：浏览器内一键发起“模拟通话”，以打字或语音转写文本模拟来电者说话，实时看到智能体的回复、工具调用轨迹与预约结果；没有电话号码也能完整演示。
- **通话记录与回放**：每通电话保存转写、意图序列、工具调用、耗时与结果标签，可按日期/结果筛选，点击查看逐轮详情。
- **营业规则配置**：营业时间、服务项目、时长、提前量、话术模板均可在前端编辑并即时生效。
- **外呼触发器**：提供 `POST /api/calls/outbound` 接口与控制台按钮，可对指定号码发起外呼（真实环境走 Twilio REST API，本地演示走模拟通道并明确标注）。

## 3. REST API 与 JSON 结构

所有接口前缀为 `/api`，响应统一为 JSON；错误响应格式为 `{"error": {"code": "...", "message": "..."}}`。

- `GET /api/health` → `{"status": "ok", "mode": "local|twilio", "brain": "rules|llm"}`
- `POST /twilio/voice`（TwiML 入口，表单编码）→ 返回 `<Connect><ConversationRelay .../></Connect>` XML，指向 `wss://<host>/ws/relay`
- `WS /ws/relay`：接收 Conversation Relay 事件 JSON，例如 `{"type": "prompt", "voicePrompt": "我想预约明天上午", "lang": "zh-CN", "last": true}`；返回 `{"type": "text", "token": "...", "last": true}` 或 `{"type": "end", "handoffData": "..."}`
- `POST /api/calls/simulate`：请求 `{"caller_name": "王小明", "utterance": "我想预约明天下午三点剪头发"}` → `{"call_id": "...", "reply": "...", "intent": "book", "tool_calls": [...], "state": {...}}`
- `POST /api/calls/outbound`：请求 `{"to": "+1...", "purpose": "appointment_reminder", "appointment_id": "..."}` → `{"call_id": "...", "status": "queued|simulated"}`
- `GET /api/calls`：查询参数 `date`、`outcome`、`page` → `{"items": [...], "total": n}`
- `GET /api/calls/{call_id}` → 通话详情，含 `turns: [{"speaker": "caller|agent", "text": "...", "ts": "..."}]`
- `GET /api/appointments`、`POST /api/appointments`、`PATCH /api/appointments/{id}`、`DELETE /api/appointments/{id}`：预约 CRUD，字段含 `id`、`customer_name`、`phone`、`service`、`start_at`、`duration_min`、`status`（`booked|rescheduled|cancelled|done`）
- `GET /api/availability?date=YYYY-MM-DD&service=...` → `{"slots": [{"start_at": "...", "available": true}]}`
- `GET /api/tickets/{ticket_id}` → `{"id": "...", "status": "...", "eta": "...", "note": "..."}`
- `GET /api/settings`、`PUT /api/settings`：营业规则与话术模板

## 4. 前端 UI 布局

单页应用，顶部导航含四个视图：**通话台**（模拟来电面板：左侧来电者输入与快捷话术按钮，中间逐轮对话气泡，右侧智能体状态、当前意图与工具调用轨迹）、**预约日历**（按日查看空档与已预约，可手动新增/取消）、**通话记录**（表格 + 筛选 + 详情抽屉）、**设置**（营业时间、服务项目、话术模板编辑）。页面顶部有模式徽章：本地模拟（绿色）/ Twilio 已连接（蓝色），避免把模拟结果误认为真实外呼。整体使用原生 CSS 实现响应式布局，无构建步骤，`uvicorn` 启动后浏览器打开根路径即可使用。

## 5. 非功能约束

- 本地运行零付费密钥：`pip install -r requirements.txt` 后 `uvicorn app.main:app --port 8000` 即可；Twilio 与 LLM 凭据均为可选环境变量（`TWILIO_ACCOUNT_SID`、`TWILIO_AUTH_TOKEN`、`TWILIO_PHONE_NUMBER`、`LLM_PROVIDER`、`LLM_API_KEY`），缺失时自动进入本地模拟模式并在 UI 明示。
- 数据存储使用 SQLite 单文件，无外部数据库依赖；所有工具调用带幂等键，重复请求不重复预约。
- 隐私：通话转写仅保存在本地；日志不打印完整电话号码（脱敏显示后四位）。
- 自动化测试：`tests/` 下使用 Python `unittest` 覆盖意图识别、工具冲突检测、模拟通话全流程、TwiML 生成与 WebSocket 事件处理，`python -m unittest discover` 一键运行。
- 仓库根目录包含开源许可证文件（MIT），满足官方“许可证须在仓库页面顶部可见”的要求。
