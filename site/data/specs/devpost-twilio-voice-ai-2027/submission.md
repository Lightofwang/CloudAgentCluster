# CallDesk — 后续提交清单（Twilio Voice AI Hackathon）

## 项目速览

CallDesk 是为小商家打造的电话语音 AI 预约与工单调度台（Track 1: The Voice AI Agent）：来电经 Twilio Conversation Relay 接入，智能体完成查空档、预约、改期与工单查询，店主在 Web 控制台回看每通电话。代码位于 hub 仓库 `projects/devpost-twilio-voice-ai-2027/`（以仓库实际目录为准），本地运行：`pip install -r requirements.txt` 后 `uvicorn app.main:app --port 8000`，浏览器打开根路径即可在零付费密钥下体验模拟来电。官方页面：https://twilio.devpost.com/ ；官方规则：https://twilio.devpost.com/rules ；提交截止：2027-01-25 17:00 PT（2027-01-26 09:00 CST）。

## 1. 演示视频要求

- **是否必须**：是。官方要求演示视频少于 3 分钟，公开上传到 YouTube 并在提交表单中提供链接；评委没有义务观看 3 分钟之后的内容。视频必须展示项目在目标设备上真实运行的画面；官方建议前 10–15 秒就展示一通真实通话成功接通，先写好简短脚本，剪掉安装、加载与静默等待。
- **平台与语言**：YouTube 公开链接；所有提交材料须为英文（或提供英文翻译/字幕）。
- **录屏脚本（约 2 分 30 秒）**：
  1. 0:00–0:15：真实拨打 Twilio 号码，智能体接听并问候（证明真实语音栈）。
  2. 0:15–0:50：来电者说“我想预约明天下午三点剪头发”，智能体确认空档并完成预约，控制台同步出现新预约。
  3. 0:50–1:20：来电者改期到后天上午，智能体完成改期；再演示一次冲突时段被礼貌拒绝并给出备选时间。
  4. 1:20–1:50：来电者查询工单状态，智能体读出进度与预计时间；演示“转人工”生成工单。
  5. 1:50–2:20：展示控制台的通话记录详情（逐轮转写、意图、工具调用轨迹）与预约日历。
  6. 2:20–2:30：一句英文收尾：项目解决什么问题、用了 Twilio 的哪部分（Conversation Relay）。

## 2. 公开部署要求

- **是否必须**：官方要求提供评委可拨打的电话号码，或可触发外呼的托管链接/入口；若应用在登录墙之后，需在测试说明中提供登录凭据。项目须在评审期结束前免费、无限制地供评委测试。官方未要求一个公开网站 URL 本身，但电话号码必须真实可拨打（或外呼触发器真实可用），这意味着后端必须部署在公网可达的地址上以接收 Twilio Webhook 与 WebSocket。
- **可行做法**：将 FastAPI 后端部署到一台有公网地址的托管环境（例如用户自己的云主机或任意支持 WebSocket 的托管平台），把 Twilio 号码的 Voice Webhook 指向 `https://<公网域名>/twilio/voice`，并确保 `wss://<公网域名>/ws/relay` 可达；控制台前端可同机托管。若只部署前端静态页（如 Netlify），无法接收 Twilio 的 WebSocket 事件，真实通话将不可用——前端静态托管只能作为控制台镜像，不能替代后端部署。
- **Twilio 账号要点（官方规则）**：需创建 Twilio 账号；免费试用账号 30 天有效、含 75 分钟语音，但 Conversation Relay 不在试用账号可用范围内。已注册参赛者可通过官方表格申请 25 美元 promo code（每人 1 个，先到先得，申请截止 2027-01-22 12:00 PT，2026-12-23 至 2027-01-04 假期期间不处理，promo code 于 2027-01-25 17:00 PT 过期），兑换方式为升级试用账号时使用。建议尽早申请，不要拖到 1 月下旬。

## 3. 平台表单填写

- **赛道**：Track 1: The Voice AI Agent（与 CallDesk 的预约/工单热线定位一致）。提交表单中具体的赛道字段名称以 Devpost 表单实际显示为准——待确认。
- **英文一句话标语（tagline）**：`CallDesk — a voice AI receptionist that answers the phone, books appointments, and shows every call in a live console.`
- **英文描述要点**（提交表单的 text description 须说明：智能体做什么、为谁而做、如何使用 Twilio）：
  - What it does: answers real phone calls via Twilio Conversation Relay, checks availability, books/reschedules/cancels appointments, looks up ticket status, and escalates to a human when needed.
  - Who it is for: small local businesses (clinics, repair shops, salons) that miss calls outside staffed hours.
  - How it uses Twilio: TwiML + Conversation Relay WebSocket for real-time speech, barge-in handling, and outbound reminder calls via the Twilio REST API.
  - How to test: dial the provided phone number, or use the web console's simulated-call panel (no phone needed).
- **代码仓库**：公开仓库（GitHub/GitLab/Bitbucket 均可），须包含全部源码、资源与运行说明，并带开源许可证文件，且许可证须能在仓库页面顶部（About 区）被识别显示。仓库 URL 填入表单的 repository 字段。
- **电话号码**：表单要求填写项目使用的电话号码（必填项）。
- **可选材料**：架构图（Architecture Diagram）为可选，建议附上 Twilio 语音栈与后端/工具层的连接图。
- **其他强制项**：表单是否另有赞助商工具标签或合规问卷——待确认（以提交表单实际字段为准）。

## 4. 评审权重与提交前检查

- **评审方式**：两阶段。Stage One 为通过/不通过筛查（项目是否契合主题、是否合理使用了官方要求的 API/SDK）；Stage Two 按五项等权标准打分（每项约 20%）：
  1. Technological Implementation：是否用好 Conversation Relay / Agent Connect / Media Streams / Elastic SIP，实时语音、打断与延迟处理，代码是否为可运行的非平凡实现，是否有效集成 AI 模型。
  2. Design：通话是否自然、轮次是否清晰、声音是否合适、错误处理是否优雅。
  3. Potential Impact：是否解决真实问题或创造让人想回拨的体验，演示是否证明智能体做到了。
  4. Innovation/Idea：概念是否原创、是否超越普通客服机器人。
  5. Presentation：视频是否展示真实通话端到端跑通、是否讲清做什么/为谁做/Twilio 如何支撑。
  同分时依次比较第 1、2、3…项标准，仍同分由评委投票。
- **奖项**：Track 1 第一名 $7,500、第二名 $3,000；Track 2 同额；Honorable Mention 6 名各 $1,500；总奖池 $30,000，均为现金。每个项目最多赢一个奖。获奖需在 10 个工作日内回传 Required Forms（获奖宣誓书等；非美国居民可能需 W-8BEN），奖金在收到完整表格后 60 天内发放。
- **提交前检查清单**：
  - [ ] 已在 Devpost 点击 Join Hackathon 完成注册，并已创建 Twilio 账号。
  - [ ] 已申请并兑换 25 美元 promo code（截止 2027-01-22 12:00 PT），账号已升级、Conversation Relay 可用。
  - [ ] 后端已部署到公网，真实拨打号码能完成一次预约全流程；电话号码已填入表单且在评审期（2027-02-04 至 2027-02-16）内保持可拨打。
  - [ ] 公开代码仓库可访问，许可证文件存在且在仓库页面顶部可见，README 含本地运行与联调说明。
  - [ ] 演示视频 < 3 分钟、YouTube 公开、前 15 秒有真实通话，链接已填入表单；视频与描述均为英文（或带英文字幕/翻译）。
  - [ ] 英文 text description 已覆盖：做什么、为谁做、如何用 Twilio、如何测试。
  - [ ] 架构图已附（可选但建议）。
  - [ ] 提交完成于 2027-01-25 17:00 PT（2027-01-26 09:00 CST）之前；获奖公布为 2027-02-19，获奖者需在 10 个工作日内回应并领取。
