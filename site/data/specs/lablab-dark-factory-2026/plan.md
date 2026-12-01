# FactoryFloor 实施计划

本计划分三个阶段。注意赛事节奏：工厂本体与脚手架可以在 kick-off（2026-12-14）之前建好（官方允许提前设计 band）；保密任务约在 2026-12-12 揭示，正式运行（被提交的那一轮）必须从 kick-off 开始。计划中 Phase 1–3 针对的是「工厂本体 + 指挥舱脚手架」，kick-off 后的任务适配步骤单列在文末。

## Phase 1 — 后端（Backend）

1. 初始化仓库结构：`app/`（后端代码）、`static/`（前端）、`mandates/`（3 份 mandate）、`tests/`、`Dockerfile`、`requirements.txt`（锁定版本）、`LICENSE`（MIT）、`FACTORY.md` 占位。
2. 用 FastAPI 实现 `spec.md` 定义的全部接口：`/api/seats`、`/api/work-items`（含 claim 与 transition）、`/api/stages` 与 results 回写、`/api/events`、`/api/deliverables`、`/api/health`。
3. 数据层使用 SQLite（标准库 `sqlite3`，单文件 `factoryfloor.db`），启动时自动建表并写入确定性演示数据（3 席位、6 工作项、4 阶段、5 交付物）。
4. 工作项状态机集中在一个模块内校验：`queued → claimed → in_progress → review → done`，任意非终态 → `failed`；非法流转返回 409。每次状态变更自动写一条 `events` 记录。
5. 阶段测试回写校验：`tests_passed + tests_failed == tests_total`，不满足返回 400；阶段状态由计数推导（全过=`passed`，有失败=`failed`，其余=`running`）。
6. 撰写 3 份通用 mandate：`mandates/planner.md`（只做拆解与排序，不写生产代码）、`mandates/builder.md`（按工作项实现，完成后必须交接给 Verifier）、`mandates/verifier.md`（只跑测试与核对，不改业务逻辑，失败必须回退并写明原因）。逐份自查：不得出现任何任务专属 endpoint、字段名、错误码。
7. 编写 `FACTORY.md`：工厂架构图（文字版）、席位分工、交接协议、如何把任务 job 粘贴进 BAND 房间、如何导出 room 记录。

验收：`uvicorn app.main:app --port 8000` 启动后，`GET /api/health` 返回 ok，演示数据可通过各 GET 接口读出，状态机非法流转返回 409。

## Phase 2 — 前端（Frontend）

1. 在 `static/` 下实现单页应用：`index.html`、`styles.css`、`app.js`，无构建步骤、无 CDN 引用，由 FastAPI 以静态文件托管。
2. 顶部导航 + 四个页签视图：总览（统计卡 + 席位卡片 + 事件流）、流水线（六列看板 + 详情抽屉，支持认领与状态流转表单）、阶段测试（表格 + 失败高亮）、交付清单（可编辑 + 核对勾选 + 「可提交」横幅）。
3. 统一状态徽章组件：绿色完成/通过、蓝色进行中、灰色排队/待定、红色失败/阻塞；所有列表数据通过 `fetch` 调用 Phase 1 的接口渲染，操作后局部刷新。
4. 响应式：桌面 1280px 四列以上布局；移动 390px 时看板列纵向堆叠、统计卡两列排布。
5. 空状态与错误状态文案齐全（如无工作项时显示引导文字；接口失败时显示重试提示）。

验收：浏览器打开 `http://localhost:8000` 可完整走通「创建工作项 → 认领 → 流转到 done → 回写阶段结果 → 勾选交付物」全流程，断网状态下页面无任何外部请求失败。

## Phase 3 — 自动化测试与验证（Automated Tests & Verification）

1. 在 `tests/` 下编写 `unittest` 套件（仅标准库 + FastAPI TestClient），至少覆盖：
   - 状态机：合法流转全部通过，非法流转（如 `queued → done`）返回 409，终态不可再流转；
   - 认领冲突：非 `queued` 工作项认领返回 409；
   - 阶段计数校验：`passed + failed != total` 返回 400；
   - 交付清单：更新单项后 `GET /api/deliverables` 反映新值；
   - 健康检查与演示数据种子完整性。
2. 离线容器验证：`docker build` 后以 `--network none` 运行容器，确认服务可启动且 `GET /api/health` 正常（对应赛事「干净容器无出网可运行」硬性要求）。
3. mandate 通用性自查：全文检索 mandate 文件，确认不含任务专属词；请另一视角通读，回答「换一个完全不同的项目，这套 mandate 能否原样使用」。
4. 演示数据重置脚本：一条命令把数据库恢复为确定性演示状态，供录制视频前使用。

验收：`python -m unittest discover tests` 全部通过；容器离线启动成功；mandate 自查无任务专属词。

## Kick-off 后适配步骤（2026-12-12 任务揭示后执行）

1. 把官方任务全文整理为一份 job 文本，粘贴进 BAND Desktop 房间（不写进 mandate）。
2. Planner 席位拆解任务为阶段与工作项，录入指挥舱流水线；Builder 按工作项实现业务模块（只改脚手架的业务层，不动外壳与状态机）；Verifier 逐阶段跑官方测试并通过 `/api/stages/{stage_id}/results` 回写结果。
3. 全程保留 BAND 房间记录（演示视频必须包含房间录制，缺失直接淘汰）；完成后导出 room 记录放进仓库。
4. 按 `submission.md` 清单完成视频、PDF 与平台表单，截止 Mon, 21 Dec 2026, 17:00 UTC（2026-12-22 01:00 CST）。
