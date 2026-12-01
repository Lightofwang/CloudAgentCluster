# 后续提交清单 — Dark Factory Hackathon / FactoryFloor

## 项目速览

FactoryFloor 是为 Dark Factory Hackathon 准备的多智能体「暗工厂」：3 个编码智能体席位（Planner / Builder / Verifier）在 BAND Desktop 房间里无人值守地完成同一道保密任务，附带一个 FastAPI + 原生前端的指挥舱看板（工作项流水线、阶段测试、交付清单）。代码在 CloudAgentCluster 仓库的 `projects/lablab-dark-factory-2026` 目录（Hub 入库后由开发流水线生成）。本地运行：`uvicorn app.main:app --port 8000` 后打开 `http://localhost:8000`；离线容器运行：`docker build -t factoryfloor . && docker run --network none -p 8000:8000 factoryfloor`。

赛事关键事实（官方页面核实，2026-12-01）：构建窗口 2026-12-14 至 2026-12-21；任务约在 kick-off 前 2 天（约 2026-12-12）揭示；提交截止 Mon, 21 Dec 2026, 17:00 UTC（即 2026-12-22 01:00 CST）；总奖池 $3,500 现金（BAND 奖 $750/$500/$250 + Starfield 小模型奖 $1,000/$600/$400）；1–6 人团队，solo 允许；全球开放，18 岁以上，非学生专属；BAND 为必备技术。注意平台条款泛述「获奖者可能需要证明身份与资格」，未细化证件类型——领奖环节可能需要身份材料，属待确认事项。

## 1. 演示视频要求

- **是否必需**：必需。时长上限 5 分钟。
- **平台/格式**：平台通用规则要求上传 MP4 或 WebM（≤300MB），且「链接不能替代上传」；但本赛事提交表单写的是「demo video (YouTube link or upload)」，两者口径不一致——**待确认**：提交时以表单实际字段为准，能上传就上传，并同时准备 YouTube 链接备用。
- **硬性内容**：视频必须包含「产出本方案的 BAND Desktop 房间录制」+ 成品讲解（walkthrough）。无房间录制直接淘汰（官方 Disqualifiers 明示）。
- **录制脚本（分步）**：
  1. 开场（约 20 秒）：一句话说明工厂目标——3 个席位无人值守交付同一道任务；画面为指挥舱总览页。
  2. 房间录制段（约 90 秒）：回放 BAND Desktop 房间关键片段——Planner 拆解、Builder 认领并实现、Verifier 回写测试结果；字幕标注每次交接。务必在正式运行期间就录屏，不要事后补录。
  3. 成品演示段（约 120 秒）：在指挥舱里走一遍流水线（创建工作项→认领→流转→阶段测试看板→交付清单全绿），再打开成品应用本身演示核心功能。
  4. 离线验证段（约 30 秒）：终端执行 `docker run --network none` 并访问健康检查，证明干净容器无出网可运行。
  5. 收尾（约 20 秒）：展示仓库结构（mandates/、FACTORY.md、room export）与小模型使用说明（冲 Starfield 小模型奖时说明所用模型）。
- 字幕放画面下三分之一，避开标题与状态徽章；英文旁白可用生成语音 + 字幕方案（沿用此前项目做法），本人无需出镜（官方未要求出镜，**待确认**表单是否有额外要求）。

## 2. 公开部署要求

- **是否需要公开 URL**：本赛事提交表单只列 Team name、project name、project description、PDF presentation、demo video、public GitHub repository，未列 live demo URL；但平台通用规则把「Live demo：working URL + 平台」列为完整提交的常规项。是否必填**待确认**——稳妥做法是仍准备一个可访问的演示地址。
- **可行方式**：前端静态部分可部署到 Netlify（GhostFeed 已验证可用）；用户约束：Vercel 不可用（手机号收不到其验证短信）、用户 VPS 直连部署不可用（会暴露 VPS 公网 IP）。后端 FastAPI 若需在线演示，Netlify 无法托管——可将演示改为「静态演示模式」（前端内置演示数据快照）或仅在视频中演示本地运行，并把 Dockerfile 作为可运行证明。
- **离线硬性要求**：服务必须能从干净容器、无出站网络构建并运行，启动失败记零分。提交前务必用 `docker build` + `--network none` 实测，并把命令写进仓库 README。

## 3. 平台表单填写

- **赛事/赛道**：Starfield Labs 平台 Dark Factory Hackathon；表单字段（官方列示）：Team name、project name、project description、PDF presentation、demo video（YouTube link or upload）、public GitHub repository。平台通用规则另要求：项目标题 ≤80 字符、短描述 ≤280 字符、长描述 ≥100 词、tracks 与 technologies 清单、PDF slides ≤50MB（表单要求时）、封面图 16:9 可选。表单是否含 tracks/technologies 字段**待确认**，先备好文本。
- **英文一句话标语（≤80 字符标题候选）**：`FactoryFloor — a hands-off dark factory of coding agents`
- **英文短描述（≤280 字符）**：`FactoryFloor is a reusable dark factory: three coding-agent seats in BAND plan, build and verify a full-stack web app with no human steering, tracked on a live factory-floor dashboard.`
- **英文长描述要点（≥100 词）**：问题（单智能体逐条提示效率低、无自检）、方案（Planner/Builder/Verifier 三席位 + 通用 mandate + 阶段测试回写）、技术（BAND Desktop、FastAPI、SQLite、原生前端、Docker 离线运行）、小模型说明（所用开源权重模型与接入方式，冲 Starfield 小模型奖）、复用声明（mandate 通用、脚手架来源，如有复用自有工具须声明——官方要求说明复用了什么）。
- **强制标签/问卷**：BAND 为必备技术（未用 BAND 无获奖资格），technologies 中必须列 BAND 与所用模型；社区标签 `#BuildYourBAND`（官方社区帖建议，非强制）。是否有合规问卷**待确认**。
- **仓库硬性内容**：public GitHub repo（评委无需 BAND 账号即可 clone）；包含 3 份 seat mandate、`FACTORY.md`、BAND room export；禁止提交 API Key/凭据（用环境变量）；提交物须原创且 MIT 兼容。

## 4. 评审权重与提交前检查

- **评审标准（赛事页）**：三项——Stages passed（阶段测试通过数）、App quality（成品应用质量）、Agent collaboration（智能体协作质量）。具体权重与阶段/测试细节在 kick-off 时公布，**待确认**，kick-off 直播（Mon, 14 Dec, 17:00 UTC）务必记录。
- **平台通用标准**（赛事页优先）：Application of technology / Originality / Business value / Presentation，各 1–5 分。
- **三大淘汰项（官方明示）**：mandate 写入任务专属细节；视频无 BAND 房间录制；服务无法从干净容器启动。
- **提交前检查清单**：
  - [ ] BAND 账号与 Desktop 已就绪，≥3 个 coding-agent seats 可运行（免费层，无需绑卡）
  - [ ] 3 份 mandate 通用性自查通过（无 endpoint/字段名/错误码）
  - [ ] 正式运行全程录屏，room export 已导出并放入仓库
  - [ ] `docker build` + `--network none` 离线启动实测通过
  - [ ] 自动化测试套件全绿（`python -m unittest discover tests`）
  - [ ] 仓库公开、含 LICENSE（MIT）、无任何密钥
  - [ ] 视频 ≤5 分钟，含房间录制段；PDF presentation 已备（≤50MB）
  - [ ] 英文标题/短描述/长描述/technologies 文本备齐，复用声明写明
  - [ ] 在截止 Mon, 21 Dec 2026, 17:00 UTC（2026-12-22 01:00 CST）前完成提交并保留确认截图
