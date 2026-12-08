---
description: CloudAgentCluster 仓库全局开发规范：所有前端开发与 UI 美化任务必须优先激活并遵循 design-taste-frontend skill，且新项目需提供 run.json 与完整测试验证。
---

# CloudAgentCluster Workspace Rules

## 1. 前端开发强制调用 `design-taste-frontend` Skill

凡是在本仓库（尤其是 `projects/<slug>/` 下的 `frontend/`、`static/` 或任何 `*.html`、`*.css`、`*.js`、`*.jsx`、`*.tsx`、`*.vue`）进行前端界面开发、页面重构或 UI 美化任务时，**必须遵守以下流程**：

1. **先读 Skill 再写代码**：在创建或修改任何前端文件之前，**必须先查找并完整阅读已安装的 `design-taste-frontend` skill（其 `SKILL.md` 文件）**，严格按照该 skill 规定的视觉品味、字体排版、色彩对比、布局节奏、动效与交互细节标准来实现界面。
2. **明确记录遵循情况**：在任务完成报告（或 `RESULT.md`）中简要说明本次前端是如何应用 `design-taste-frontend` skill 的规范进行设计与实现的。
3. **未发现时的兜底**：若当前运行机器上确实未安装 `design-taste-frontend` skill，必须在输出中明确提示“当前环境未发现 `design-taste-frontend`”，同时遵循高审美、反模板化（anti-generic）的专业 UI 标准完成开发。

## 2. Hackathon 项目交付与启动契约

- 每个新开发的参赛项目（`projects/<slug>/`）必须在根目录包含标准的 `run.json`（含 `runtime`、`requirements`、`prepare`、`start`、`health_url`），确保可通过 `python scripts/run_project.py start <slug>` 一键拉起。
- 提交或标记项目为 `completed` 前，必须完整运行项目单元测试且全部通过。
