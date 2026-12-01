# FactoryFloor — 多智能体暗工厂指挥舱与全栈脚手架

## 项目概述

FactoryFloor 是为 Dark Factory Hackathon（Starfield Labs，原 Lablab.ai）准备的一套可复用的「暗工厂」（dark factory）：一支由至少 3 个编码智能体席位（seat）组成的团队，在 BAND Desktop 的协作房间（room）里无人值守地完成「规划 → 构建 → 自检 → 交付」全流程。本仓库同时包含两部分：

1. **工厂本体**：3 个席位的通用 mandate 文件（Planner / Builder / Verifier）、`FACTORY.md` 工厂说明、以及一套零付费、离线可运行的全栈 Web 脚手架（Python FastAPI 后端 + 原生 HTML/CSS/JS 前端）。mandate 必须通用，不得写入任何任务专属的 endpoint 路径、字段名或错误码——任务细节只在 kick-off 时粘贴进 BAND 房间。
2. **指挥舱 Web 应用**：一个本地运行的看板，用于在工厂运行时实时查看席位状态、工作项交接、阶段测试结果与最终交付物。它同时是工厂在未知任务上交付全栈应用时的标准外壳：任务揭示后，工厂只需在脚手架的业务模块里填入任务逻辑，指挥舱的外壳（导航、状态徽章、日志流）保持不变。

赛事背景（官方页面核实）：所有团队做同一道保密任务，任务在 kick-off 前约 2 天（约 2026-12-12）揭示；构建窗口为 2026-12-14 至 2026-12-21；提交截止为 Mon, 21 Dec 2026, 17:00 UTC（即 2026-12-22 01:00 CST）。评审看三项：Stages passed（阶段测试通过数）、App quality（成品应用质量）、Agent collaboration（智能体协作质量），具体权重在 kick-off 时公布（待确认）。BAND 是必备技术，未使用 BAND 的团队无获奖资格。

## 核心功能

- **席位与 mandate 管理**：展示 3 个席位（Planner、Builder、Verifier）的 mandate 全文、职责边界与交接规则；mandate 文件存放在仓库 `mandates/` 目录，指挥舱只读展示，不可在线编辑（防止把任务细节写进 mandate）。
- **工作项流水线**：工作项（work item）按 `queued → claimed → in_progress → review → done / failed` 状态流转，记录认领席位、起止时间与交接备注；支持手动创建工作项（用于 kick-off 时把任务拆解结果录入）。
- **阶段测试看板**：阶段（stage）列表与每阶段的测试通过/失败计数；测试结果由 Verifier 席位通过 API 回写，指挥舱以徽章形式展示，失败项高亮。
- **运行日志流**：按时间倒序展示工厂事件（认领、交接、测试、交付），支持按席位与事件类型过滤。
- **交付物清单**：汇总最终交付物（仓库地址、FACTORY.md、BAND room export 文件名、演示视频文件名），逐项勾选核对，缺项时给出醒目提示。
- **离线演示数据**：内置一组确定性的演示数据（3 席位、6 工作项、4 阶段），无任何外部请求即可完整演示；所有数据存于本地 SQLite 文件。

## REST API 接口与 JSON 结构

后端使用 FastAPI，本地端口 `8000`，全部接口返回 JSON。错误统一返回 `{"detail": "<message>"}`，HTTP 状态码遵循 REST 惯例（400 参数错误、404 不存在、409 状态冲突）。

### `GET /api/seats`

返回全部席位及其 mandate 摘要。

```json
{
  "seats": [
    {
      "seat_id": "planner",
      "display_name": "Planner",
      "mandate_path": "mandates/planner.md",
      "mandate_excerpt": "Owns decomposition and sequencing. Never writes production code...",
      "status": "idle"
    }
  ]
}
```

`status` 取值：`idle`、`working`、`blocked`。

### `GET /api/work-items` / `POST /api/work-items`

列表支持查询参数 `status` 与 `assignee` 过滤。创建请求体：

```json
{
  "title": "Implement stage-1 endpoints",
  "description": "Build the REST endpoints required by stage 1 tests.",
  "stage_id": "stage-1"
}
```

响应对象字段：`work_item_id`、`title`、`description`、`stage_id`、`status`、`assignee`（可为 `null`）、`created_at`、`updated_at`、`handoff_notes`（字符串数组）。

### `POST /api/work-items/{work_item_id}/claim`

请求体 `{"seat_id": "builder"}`。仅当工作项处于 `queued` 时可认领，否则返回 409。成功后状态变为 `claimed`，并写入一条日志事件。

### `POST /api/work-items/{work_item_id}/transition`

请求体 `{"to_status": "in_progress", "note": "Started backend module."}`。合法流转：`claimed → in_progress → review → done`，任意非终态可流转到 `failed`；`done` 与 `failed` 为终态。非法流转返回 409。`note` 会追加进 `handoff_notes`。

### `GET /api/stages` / `POST /api/stages/{stage_id}/results`

阶段对象：`stage_id`、`title`、`tests_total`、`tests_passed`、`tests_failed`、`status`（`pending`、`running`、`passed`、`failed`）。回写测试结果请求体：

```json
{
  "tests_total": 12,
  "tests_passed": 11,
  "tests_failed": 1,
  "reported_by": "verifier"
}
```

`tests_passed + tests_failed` 必须等于 `tests_total`，否则返回 400。

### `GET /api/events`

查询参数：`seat_id`、`event_type`、`limit`（默认 50，上限 200）。事件对象：`event_id`、`event_type`（`claim`、`transition`、`test_result`、`delivery`、`note`）、`seat_id`、`work_item_id`（可为 `null`）、`message`、`created_at`。

### `GET /api/deliverables` / `PUT /api/deliverables/{key}`

交付物清单固定 5 项：`repo_url`、`factory_doc`、`room_export`、`demo_video`、`service_container`。每项含 `key`、`label`、`value`（可为 `null`）、`verified`（布尔）。`PUT` 请求体 `{"value": "...", "verified": true}` 更新单项。

### `GET /api/health`

返回 `{"status": "ok", "version": "1.0.0"}`，供容器健康检查使用。

## 前端界面布局

单页应用，原生 HTML/CSS/JS，无构建步骤，由 FastAPI 静态托管。整体为深色「工厂车间」风格，顶部导航栏 + 四个视图（页签切换）：

- **总览（Overview）**：顶部 4 张统计卡（席位总数、工作项完成率、阶段通过数、待核对交付物数）；下方左侧为席位卡片列（名称、状态徽章、mandate 摘要），右侧为最近事件流。
- **流水线（Pipeline）**：按状态分列的工作项看板（Queued / Claimed / In Progress / Review / Done / Failed），卡片显示标题、所属阶段、认领席位；点击卡片打开详情抽屉，可执行认领与状态流转并填写交接备注。
- **阶段测试（Stages）**：阶段表格，列包括阶段名、测试总数、通过、失败、状态徽章；失败数大于 0 时整行高亮。
- **交付清单（Deliverables）**：5 项交付物的勾选清单，可编辑每项的值并标记已核对；全部核对后显示绿色「可提交」横幅。

所有状态徽章颜色语义固定：绿色=完成/通过，蓝色=进行中，灰色=排队/待定，红色=失败/阻塞。页面在 1280px 桌面与 390px 移动宽度下均可正常阅读（看板列在移动端纵向堆叠）。

## 非功能约束

- **零付费、零密钥**：本地运行不需要任何付费 API Key；智能体模型通过 BAND 免费层接入，仓库内不存放任何凭据，配置一律走环境变量。
- **离线容器可运行**：服务必须能从干净容器、无出站网络的环境中构建并启动（赛事硬性要求，启动失败记零分）；因此后端依赖锁定版本并随仓库提供 `Dockerfile`，前端不引用任何 CDN 资源，演示数据内置。
- **任务无关性**：mandate 文件禁止出现任务专属细节（endpoint 路径、字段名、错误码）；任务细节只出现在 kick-off 时粘贴进 BAND 房间的 job 文本中。验收标准：另一支做完全不同项目的团队能否原样使用这套 mandate。
- **确定性演示**：演示数据固定，同一命令在任何机器上得到相同界面，便于录制演示视频。
- **测试覆盖**：后端核心逻辑（状态机、测试计数校验、交付清单）必须有自动化 `unittest` 套件，离线可跑。
- **许可**：提交物须为原创且 MIT 兼容（官方页面要求）；仓库附 MIT `LICENSE`。
