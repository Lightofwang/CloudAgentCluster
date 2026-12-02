# CallDesk — 语音预约与工单调度台：实施计划

## Phase 1：后端（FastAPI + 对话引擎 + 工具层）

1. 初始化项目骨架：`app/main.py`（FastAPI 应用与静态文件挂载）、`app/db.py`（SQLite 初始化与表结构：`appointments`、`calls`、`call_turns`、`settings`、`tickets`）、`requirements.txt`（`fastapi`、`uvicorn`、`websockets`，不引入付费服务 SDK 的硬依赖）。
2. 实现业务工具层 `app/tools.py`：`check_availability`（按营业时间与已有预约计算空档）、`book_appointment`（冲突检测 + 幂等键）、`reschedule_appointment`、`cancel_appointment`、`lookup_ticket`、`escalate_to_human`（生成转人工工单并记录原因）。
3. 实现对话大脑 `app/brain.py`：规则意图识别（关键词 + 正则 + 状态机，覆盖预约/改期/取消/查状态/营业时间/转人工/兜底），多轮槽位填充（服务、日期、时间、姓名、电话）；预留 LLM 适配层（环境变量 `LLM_PROVIDER` 切换，未配置时回落规则引擎并记录日志）。
4. 实现 Twilio 接入：`POST /twilio/voice` 返回 Conversation Relay 的 TwiML；`WS /ws/relay` 处理 `setup`/`prompt`/`dtmf`/`interrupt` 事件并返回 `text`/`end` 指令；`POST /api/calls/outbound` 在配置了 Twilio 凭据时调用 Twilio REST API 发起外呼，未配置时走模拟通道并返回 `status: "simulated"`。
5. 实现 REST API：通话模拟、通话记录查询、预约 CRUD、空档查询、工单查询、设置读写；统一错误格式与电话号码脱敏。
6. 阶段验收：`uvicorn` 启动后 `GET /api/health` 返回正常；用 `curl` 完成一次“查空档 → 预约 → 取消”的完整链路。

## Phase 2：前端（原生 HTML/CSS/JS 控制台）

1. `static/index.html` 单页结构：顶部导航（通话台 / 预约日历 / 通话记录 / 设置）与模式徽章（本地模拟 / Twilio 已连接）。
2. 通话台视图：来电者输入框 + 快捷话术按钮（如“我想预约明天”“改到后天”“查一下我的工单”）、逐轮对话气泡、右侧智能体状态卡（当前意图、已填充槽位、工具调用轨迹）。
3. 预约日历视图：按日渲染空档与已预约列表，支持手动新增/取消预约。
4. 通话记录视图：表格展示时间、来电者、意图、结果，支持筛选，点击打开详情抽屉查看逐轮转写。
5. 设置视图：营业时间、服务项目与时长、话术模板的表单编辑，保存后即时生效。
6. 阶段验收：浏览器打开根路径，无需任何密钥即可完成一通模拟预约电话并在日历中看到新预约。

## Phase 3：自动化测试与验证

1. 编写 `tests/test_brain.py`：各意图的识别与槽位填充、多轮改期/取消流程、兜底话术。
2. 编写 `tests/test_tools.py`：空档计算、预约冲突、幂等键去重、取消后空档释放。
3. 编写 `tests/test_api.py`：使用 FastAPI TestClient 覆盖模拟通话全流程、预约 CRUD、TwiML 入口返回的 XML 包含 Conversation Relay 指向、WebSocket 事件往返（`prompt` → `text`）。
4. 运行 `python -m unittest discover -s tests -v`，全部通过后在 README 中记录运行命令与截图说明。
5. 真实 Twilio 联调（可选、需用户账号）：按 submission.md 的步骤申请 promo code、升级试用账号、配置号码 Webhook 到公网地址，用真实电话拨打验证并录制演示视频；联调结果回填 README 的 “Live call” 章节。
