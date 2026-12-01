import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "scripts"))

from ingest_spec import TZ_CN, expected_passcode_hash, ingest_entry, parse_issue_markdown  # noqa: E402
from publish_project import publish_project  # noqa: E402
from run_project import detect_project_spec, find_free_port, list_projects, start_project  # noqa: E402
from scaffold_fullstack import scaffold_project  # noqa: E402
from sync_and_queue import _is_owner_trusted, claim_next_task, mark_status, sync_from_site_url  # noqa: E402


class QuietHTTPHandler(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:
        pass


class TestHackathonPipeline(unittest.TestCase):
    def setUp(self):
        self.tmp_obj = tempfile.TemporaryDirectory()
        self.tmp_root = Path(self.tmp_obj.name)
        (self.tmp_root / "site" / "data" / "specs").mkdir(parents=True, exist_ok=True)
        (self.tmp_root / "projects").mkdir(parents=True, exist_ok=True)

        # 初始化隔离测试的 hackathons.json
        init_index = {
            "updated_at": "2026-11-16T10:00:00+08:00",
            "site_config": {
                "github_owner": "Lightofwang",
                "github_repo": "CloudAgentCluster",
                "default_branch": "main",
            },
            "hackathons": [],
        }
        (self.tmp_root / "site" / "data" / "hackathons.json").write_text(
            json.dumps(init_index, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def tearDown(self):
        self.tmp_obj.cleanup()

    def test_01_ingest_from_structured_issue_markdown(self):
        issue_body = """
<!--HACKATHON_META_START-->
```json
{
  "slug": "lablab-agent-mesh-2026",
  "title": "Lablab Agent Mesh Hackathon",
  "platform": "lablab",
  "source_url": "https://lablab.ai/event/agent-mesh",
  "deadline": "2026-12-30T23:59:00Z",
  "prize_pool": "$30,000",
  "match_score": 94,
  "tags": ["AI Agent", "Full-Stack"],
  "summary": "多节点 Agent 协同编排演示面板"
}
```
<!--HACKATHON_META_END-->

<!--SPEC_START-->
# Spec: Lablab Agent Mesh
## 1. 功能
提供实时 Agent 拓扑状态查询 API。
<!--SPEC_END-->

<!--PLAN_START-->
# Plan: Lablab Agent Mesh
## Phase 1
完成后端与前端集成测试。
<!--PLAN_END-->
"""
        payload = parse_issue_markdown(issue_body, title="[Hackathon Spec] Lablab Agent Mesh Hackathon")
        entry = ingest_entry(payload, self.tmp_root)

        self.assertEqual(entry["slug"], "lablab-agent-mesh-2026")
        self.assertEqual(entry["status"], "pending_dev")
        spec_file = self.tmp_root / "site" / "data" / "specs" / "lablab-agent-mesh-2026" / "spec.md"
        plan_file = self.tmp_root / "site" / "data" / "specs" / "lablab-agent-mesh-2026" / "plan.md"
        self.assertTrue(spec_file.exists())
        self.assertTrue(plan_file.exists())
        self.assertIn("Lablab Agent Mesh", spec_file.read_text(encoding="utf-8"))

        index_data = json.loads((self.tmp_root / "site" / "data" / "hackathons.json").read_text(encoding="utf-8"))
        self.assertEqual(len(index_data["hackathons"]), 1)
        self.assertEqual(index_data["hackathons"][0]["slug"], "lablab-agent-mesh-2026")

    def test_02_ingest_from_issue_form_headings_and_reset(self):
        form_body = """
### 比赛名称 (Title)
DoraHacks DeAI Builder Challenge

### 唯一标识 (Slug)
dorahacks-deai-builder

### 所属平台 (Platform)
dorahacks

### 比赛链接 (Source URL)
https://dorahacks.io/hackathon/deai

### 奖金池 (Prize Pool)
$40,000

### 匹配度评分 (1-100)
91

### 标签 (Tags)
Web3, AI Agent

### 一句话简介 (Summary)
去中心化 AI 任务调度看板

### Spec 设计文档 (spec.md)
# Spec: DeAI Builder
提供链下 Agent 执行校验接口。

### Plan 实施计划 (plan.md)
# Plan: DeAI Builder
实现 HTTP 校验服务与前端视图。
"""
        payload = parse_issue_markdown(form_body)
        entry = ingest_entry(payload, self.tmp_root)
        self.assertEqual(entry["slug"], "dorahacks-deai-builder")
        self.assertEqual(entry["platform"], "dorahacks")
        self.assertEqual(entry["match_score"], 91)

        # 标记完成再测试 trigger-dev 重置
        mark_status("dorahacks-deai-builder", "completed", self.tmp_root, repo_url="https://github.com/test/repo")
        reset_payload = parse_issue_markdown('<!--TRIGGER_DEV_START-->\n{"reset_slug": "dorahacks-deai-builder"}\n<!--TRIGGER_DEV_END-->')
        reset_entry = ingest_entry(reset_payload, self.tmp_root)
        self.assertEqual(reset_entry["status"], "pending_dev")
        self.assertEqual(reset_entry["completed_at"], "")

    def test_03_remote_site_http_sync_scaffold_and_publish_dry_run(self):
        # 1. 准备一个托管在“远端网站”目录上的 Spec/Plan 数据源
        remote_site_dir = self.tmp_root / "remote_pages_site"
        (remote_site_dir / "data" / "specs" / "remote-hack-2026").mkdir(parents=True, exist_ok=True)
        (remote_site_dir / "data" / "specs" / "remote-hack-2026" / "spec.md").write_text(
            "# Spec: Remote Hackathon Project\n\n支持通过网站远程读取 Spec 并自动开发。",
            encoding="utf-8",
        )
        (remote_site_dir / "data" / "specs" / "remote-hack-2026" / "plan.md").write_text(
            "# Plan: Remote Hackathon Project\n\n1. 构建全栈脚手架 2. 运行自动化测试。",
            encoding="utf-8",
        )
        remote_index = {
            "updated_at": "2026-11-16T10:30:00+08:00",
            "site_config": {
                "github_owner": "Lightofwang",
                "github_repo": "CloudAgentCluster",
                "default_branch": "main",
            },
            "hackathons": [
                {
                    "id": "remote-hack-2026",
                    "slug": "remote-hack-2026",
                    "title": "Remote HTTP Sync Test Hackathon",
                    "platform": "devpost",
                    "source_url": "https://devpost.com/hackathons/remote",
                    "deadline": "2026-12-31T23:59:00Z",
                    "prize_pool": "$10,000",
                    "tags": ["AI", "Web"],
                    "match_score": 95,
                    "status": "pending_dev",
                    "spec_path": "data/specs/remote-hack-2026/spec.md",
                    "plan_path": "data/specs/remote-hack-2026/plan.md",
                    "project_type": "fullstack-web",
                    "summary": "测试从网站 HTTP URL 拉取队列并生成代码",
                    "repo_url": "",
                    "fallback_path": "projects/remote-hack-2026",
                    "created_at": "2026-11-16T10:30:00+08:00",
                    "completed_at": "",
                }
            ],
        }
        (remote_site_dir / "data" / "hackathons.json").write_text(
            json.dumps(remote_index, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        handler = partial(QuietHTTPHandler, directory=str(remote_site_dir))
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        try:
            site_url = f"http://127.0.0.1:{port}"
            synced = sync_from_site_url(site_url, self.tmp_root)
            self.assertEqual(len(synced["hackathons"]), 1)
            self.assertEqual(synced["hackathons"][0]["slug"], "remote-hack-2026")

            local_spec = self.tmp_root / "site" / "data" / "specs" / "remote-hack-2026" / "spec.md"
            local_plan = self.tmp_root / "site" / "data" / "specs" / "remote-hack-2026" / "plan.md"
            self.assertTrue(local_spec.exists())
            self.assertTrue(local_plan.exists())
            self.assertIn("Remote Hackathon Project", local_spec.read_text(encoding="utf-8"))

            # 2. 生成全栈脚手架
            project_dir = scaffold_project("remote-hack-2026", self.tmp_root)
            self.assertTrue((project_dir / "backend" / "server.py").exists())
            self.assertTrue((project_dir / "frontend" / "index.html").exists())
            self.assertTrue((project_dir / "tests" / "test_app.py").exists())

            # 3. 执行 publish_project --dry-run（真实执行脚手架里的 unittest 并流转状态）
            result = publish_project("remote-hack-2026", self.tmp_root, dry_run=True)
            self.assertTrue(result["tests_passed"])
            self.assertEqual(result["entry"]["status"], "completed")
            self.assertEqual(
                result["repo_url"],
                "https://github.com/Lightofwang/CloudAgentCluster/tree/main/projects/remote-hack-2026",
            )
        finally:
            server.shutdown()
            server.server_close()

    def test_04_cli_list_from_real_site_via_http(self):
        """验证通过命令行调用 scripts/sync_and_queue.py list --site-url 读取真实 site/ 目录。"""
        handler = partial(QuietHTTPHandler, directory=str(ROOT_DIR / "site"))
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        try:
            # 将真实 site/ 复制到临时目录以验证 CLI 同步不污染工作区文件
            cli_root = self.tmp_root / "cli_workspace"
            shutil.copytree(ROOT_DIR / "site", cli_root / "site")
            res = subprocess.run(
                [
                    sys.executable,
                    str(ROOT_DIR / "scripts" / "sync_and_queue.py"),
                    "list",
                    "--root-dir",
                    str(cli_root),
                    "--site-url",
                    f"http://127.0.0.1:{port}",
                    "--json",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            items = json.loads(res.stdout)
            self.assertGreaterEqual(len(items), 1)
            self.assertTrue(all(item.get("slug") for item in items))
        finally:
            server.shutdown()
            server.server_close()

    def test_05_security_rejects_unauthorized_actor_and_wrong_passcode(self):
        prev_passcode = os.environ.get("HUB_PASSCODE")
        os.environ["HUB_PASSCODE"] = "test-only-dummy-passcode"
        try:
            base_payload = {
                "slug": "sec-test-hack",
                "title": "Security Gate Test",
                "platform": "devpost",
                "spec_content": "# Spec",
                "plan_content": "# Plan",
                "auth_hash": expected_passcode_hash(),
            }

            # 1. 非本人提交必须被拒绝
            with self.assertRaises(PermissionError):
                ingest_entry(base_payload, self.tmp_root, actor="random-stranger", require_auth=True)

            # 2. 口令错误或缺失必须被拒绝
            bad_pass_payload = dict(base_payload)
            bad_pass_payload["auth_hash"] = "0" * 64
            with self.assertRaises(PermissionError):
                ingest_entry(bad_pass_payload, self.tmp_root, actor="Lightofwang", require_auth=True)

            # 3. 本人 + 正确口令（或明文 passcode）放行入库
            valid_payload = dict(base_payload)
            valid_payload.pop("auth_hash")
            valid_payload["passcode"] = "test-only-dummy-passcode"
            entry = ingest_entry(valid_payload, self.tmp_root, actor="Lightofwang", require_auth=True)
            self.assertEqual(entry["submitted_by"], "Lightofwang")
            self.assertTrue(_is_owner_trusted(entry))
            self.assertFalse(_is_owner_trusted({"slug": "evil", "submitted_by": "attacker"}))
        finally:
            if prev_passcode is None:
                os.environ.pop("HUB_PASSCODE", None)
            else:
                os.environ["HUB_PASSCODE"] = prev_passcode

    def test_06_frontend_hash_injection_pattern(self):
        """验证 deploy-pages 使用的正则能正确把自定义口令的 SHA-256 注入真实 site/assets/app.js。"""
        app_js = (ROOT_DIR / "site" / "assets" / "app.js").read_text(encoding="utf-8")
        custom_secret = "my-memorable-secret-2026"
        expected_digest = hashlib.sha256(custom_secret.encode("utf-8")).hexdigest()
        updated, count = re.subn(
            r'(const\s+EXPECTED_PASSCODE_HASH\s*=\s*")([a-f0-9]{64})(")',
            rf"\g<1>{expected_digest}\g<3>",
            app_js,
        )
        self.assertEqual(count, 1)
        self.assertIn(expected_digest, updated)

    def test_07_distributed_atomic_claim_and_lease_expiry(self):
        """模拟本地 App 与 EC2 CLI 通过远端 Bare Git 仓库并发 CAS 抢单与租约超时回收。"""
        bare_dir = self.tmp_root / "remote_origin.git"
        seed_dir = self.tmp_root / "seed_repo"
        node_local = self.tmp_root / "node_local"
        node_ec2 = self.tmp_root / "node_ec2"

        subprocess.run(["git", "init", "--bare", "-b", "main", str(bare_dir)], check=True, capture_output=True)
        subprocess.run(["git", "clone", str(bare_dir), str(seed_dir)], check=True, capture_output=True)
        for repo in (seed_dir,):
            subprocess.run(["git", "-C", str(repo), "checkout", "-B", "main"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(repo), "config", "user.name", "Tester"], check=True)
            subprocess.run(["git", "-C", str(repo), "config", "user.email", "tester@example.com"], check=True)

        stale_time = (datetime.now(TZ_CN) - timedelta(hours=3)).replace(microsecond=0).isoformat()
        for slug, status, claimed_at in [
            ("task-alpha", "pending_dev", ""),
            ("task-beta", "pending_dev", ""),
            ("task-stale", "in_progress", stale_time),
        ]:
            spec_dir = seed_dir / "site" / "data" / "specs" / slug
            spec_dir.mkdir(parents=True, exist_ok=True)
            (spec_dir / "spec.md").write_text(f"# Spec {slug}\n", encoding="utf-8")
            (spec_dir / "plan.md").write_text(f"# Plan {slug}\n", encoding="utf-8")
            (spec_dir / "meta.json").write_text(
                json.dumps({"slug": slug, "status": status}, ensure_ascii=False),
                encoding="utf-8",
            )

        index_payload = {
            "updated_at": "2026-11-16T16:00:00+08:00",
            "site_config": {"github_owner": "Lightofwang", "github_repo": "CloudAgentCluster", "default_branch": "main"},
            "hackathons": [
                {
                    "id": "task-alpha",
                    "slug": "task-alpha",
                    "title": "Alpha Hackathon",
                    "platform": "devpost",
                    "status": "pending_dev",
                    "submitted_by": "Lightofwang",
                },
                {
                    "id": "task-beta",
                    "slug": "task-beta",
                    "title": "Beta Hackathon",
                    "platform": "lablab",
                    "status": "pending_dev",
                    "submitted_by": "Lightofwang",
                },
                {
                    "id": "task-stale",
                    "slug": "task-stale",
                    "title": "Stale Zombie Task",
                    "platform": "dorahacks",
                    "status": "in_progress",
                    "claimed_by": "crashed-node",
                    "claimed_at": stale_time,
                    "submitted_by": "Lightofwang",
                },
            ],
        }
        (seed_dir / "site" / "data" / "hackathons.json").write_text(
            json.dumps(index_payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        subprocess.run(["git", "-C", str(seed_dir), "add", "-A"], check=True)
        subprocess.run(["git", "-C", str(seed_dir), "commit", "-m", "seed queue"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(seed_dir), "push", "-u", "origin", "main"], check=True, capture_output=True)

        # 两个独立工作区同时克隆（模拟本地 Antigravity App 和 EC2 CLI）
        for workdir, name in ((node_local, "local-app"), (node_ec2, "ec2-cli")):
            subprocess.run(["git", "clone", str(bare_dir), str(workdir)], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(workdir), "config", "user.name", name], check=True)
            subprocess.run(["git", "-C", str(workdir), "config", "user.email", f"{name}@example.com"], check=True)

        # 1. 本地 App 先抢到 task-alpha 并推送至 origin/main
        claimed_local = claim_next_task(node_local, worker_id="local-app")
        self.assertIsNotNone(claimed_local)
        self.assertEqual(claimed_local["slug"], "task-alpha")
        self.assertEqual(claimed_local["claimed_by"], "local-app")

        # 2. EC2 CLI 在持有旧视图的情况下同时发起抢单，冲突回滚并自动 pull 后改抢 task-beta
        claimed_ec2 = claim_next_task(node_ec2, worker_id="ec2-cli")
        self.assertIsNotNone(claimed_ec2)
        self.assertEqual(claimed_ec2["slug"], "task-beta")
        self.assertEqual(claimed_ec2["claimed_by"], "ec2-cli")

        # 3. 租约未过期时不回收 task-stale
        not_expired = claim_next_task(node_local, worker_id="local-app", lease_minutes=300)
        self.assertIsNone(not_expired)

        # 4. 租约已超过 120 分钟后，EC2 CLI 自动接管僵尸任务 task-stale
        reclaimed = claim_next_task(node_ec2, worker_id="ec2-cli", lease_minutes=120)
        self.assertIsNotNone(reclaimed)
        self.assertEqual(reclaimed["slug"], "task-stale")
        self.assertEqual(reclaimed["claimed_by"], "ec2-cli")

        # 5. 所有任务均已被占用且未过期时，再抢返回 None（绝不冲突重复领取）
        none_left = claim_next_task(node_local, worker_id="local-app", lease_minutes=120)
        self.assertIsNone(none_left)

    def test_08_run_project_detection_and_run_json(self):
        """验证统一启动器 run_project.py 对现有真实项目与 run.json 的探测及空闲端口分配。"""
        items = {item["slug"]: item for item in list_projects(ROOT_DIR / "projects")}
        self.assertGreaterEqual(len(items), 1)

        # 验证真实存在的多形态项目均可正确探测
        if "devpost-skys-the-limit-2026" in items:
            self.assertEqual(items["devpost-skys-the-limit-2026"]["prepare"], ["{python} -m app.seed"])
            self.assertIn("main:app", items["devpost-skys-the-limit-2026"]["start"])
        if "devpost-relate-neo4j-2026" in items:
            self.assertIn("app.main:app", items["devpost-relate-neo4j-2026"]["start"])

        # 验证自定义 run.json 优先级高于自动探测
        custom_proj = self.tmp_root / "projects" / "custom-node-app"
        custom_proj.mkdir(parents=True, exist_ok=True)
        (custom_proj / "run.json").write_text(
            json.dumps(
                {
                    "runtime": "node",
                    "requirements": "package.json",
                    "prepare": [],
                    "start": ["npm", "run", "dev", "--", "--port", "{port}"],
                    "health_url": "/healthz",
                }
            ),
            encoding="utf-8",
        )
        spec = detect_project_spec(custom_proj)
        self.assertEqual(spec["source"], "run.json")
        self.assertEqual(spec["runtime"], "node")

        # 验证端口探测与临时标准库项目 dry-run 启动
        py_proj = self.tmp_root / "projects" / "py-stdlib-app"
        (py_proj / "backend").mkdir(parents=True, exist_ok=True)
        (py_proj / "backend" / "server.py").write_text("# dummy server\n", encoding="utf-8")
        free_port = find_free_port("127.0.0.1", preferred=18900)
        self.assertGreaterEqual(free_port, 18900)
        exit_code = start_project("py-stdlib-app", self.tmp_root / "projects", preferred_port=18900, dry_run=True)
        self.assertEqual(exit_code, 0)

    def test_09_submission_checklist_ingest_and_submission_only_mode(self):
        """验证 submission.md 完整入库，以及为已完成比赛仅补全提交清单而不重置 status。"""
        full_body = """
<!--HACKATHON_META_START-->
```json
{
  "slug": "sub-check-hack",
  "title": "Submission Checklist Test",
  "platform": "devpost",
  "source_url": "https://devpost.com/hackathons/sub-check"
}
```
<!--HACKATHON_META_END-->

<!--SPEC_START-->
# Spec
<!--SPEC_END-->

<!--PLAN_START-->
# Plan
<!--PLAN_END-->

<!--SUBMISSION_START-->
# 参赛提交清单
- [ ] 录制 2 分钟 Demo 视频
<!--SUBMISSION_END-->
"""
        payload = parse_issue_markdown(full_body)
        entry = ingest_entry(payload, self.tmp_root)
        self.assertEqual(entry["submission_path"], "data/specs/sub-check-hack/submission.md")
        sub_file = self.tmp_root / "site" / "data" / "specs" / "sub-check-hack" / "submission.md"
        self.assertTrue(sub_file.exists())
        self.assertIn("录制 2 分钟 Demo 视频", sub_file.read_text(encoding="utf-8"))

        # 模拟比赛已开发完成，再以 submission_only 模式更新清单，验证 status 保持 completed
        mark_status("sub-check-hack", "completed", self.tmp_root, repo_url="https://github.com/test/sub-check")
        update_body = """
<!--HACKATHON_META_START-->
```json
{
  "slug": "sub-check-hack",
  "title": "Submission Checklist Test",
  "submission_only": true
}
```
<!--HACKATHON_META_END-->

<!--SUBMISSION_START-->
# 参赛提交清单 (已更新)
- [ ] 录制 3 分钟视频并部署公网 URL
<!--SUBMISSION_END-->
"""
        update_payload = parse_issue_markdown(update_body)
        updated_entry = ingest_entry(update_payload, self.tmp_root)
        self.assertEqual(updated_entry["status"], "completed")
        self.assertEqual(updated_entry["repo_url"], "https://github.com/test/sub-check")
        self.assertIn("部署公网 URL", sub_file.read_text(encoding="utf-8"))

    def test_10_archive_and_unarchive_workflow(self):
        """验证标记项目为已完结归档 (archived) 与取消归档全链路，且归档项目绝不会被重新抢单。"""
        entry = ingest_entry(
            {
                "slug": "archive-demo-hack",
                "title": "Archive Workflow Test",
                "platform": "devpost",
                "spec_content": "# Spec",
                "plan_content": "# Plan",
            },
            self.tmp_root,
        )
        self.assertEqual(entry["status"], "pending_dev")
        mark_status("archive-demo-hack", "completed", self.tmp_root, repo_url="https://github.com/Lightofwang/demo")

        # 1. 通过 Issue trigger-dev 标记块归档
        prev_pass = os.environ.get("HUB_PASSCODE")
        os.environ["HUB_PASSCODE"] = "archive-test-secret"
        try:
            auth_hash = expected_passcode_hash()
            arch_body = f'<!--TRIGGER_DEV_START-->\n{{"archive_slug": "archive-demo-hack", "auth_hash": "{auth_hash}"}}\n<!--TRIGGER_DEV_END-->'
            arch_payload = parse_issue_markdown(arch_body)
            archived = ingest_entry(arch_payload, self.tmp_root, actor="Lightofwang", require_auth=True)
            self.assertEqual(archived["status"], "archived")
            self.assertTrue(bool(archived.get("archived_at")))
            self.assertEqual(archived["repo_url"], "https://github.com/Lightofwang/demo")

            # 确认已归档项目不会被 claim_next_task 误领
            self.assertIsNone(claim_next_task(self.tmp_root, worker_id="test-worker", local_only=True))

            # 2. 通过取消归档指令恢复为 completed（因为已有 repo_url）
            unarch_body = f'<!--TRIGGER_DEV_START-->\n{{"unarchive_slug": "archive-demo-hack", "auth_hash": "{auth_hash}"}}\n<!--TRIGGER_DEV_END-->'
            unarch_payload = parse_issue_markdown(unarch_body)
            restored = ingest_entry(unarch_payload, self.tmp_root, actor="Lightofwang", require_auth=True)
            self.assertEqual(restored["status"], "completed")
            self.assertEqual(restored["archived_at"], "")
        finally:
            if prev_pass is None:
                os.environ.pop("HUB_PASSCODE", None)
            else:
                os.environ["HUB_PASSCODE"] = prev_pass

        # 3. 验证 sync_and_queue mark --status archived 直接可用
        marked = mark_status("archive-demo-hack", "archived", self.tmp_root)
        self.assertEqual(marked["status"], "archived")
        self.assertTrue(bool(marked.get("archived_at")))

    def test_11_skip_unwanted_project_workflow(self):
        """验证标记不想做 (skipped) 时可选清理代码、run_project.py 默认隐藏以及恢复关注。"""
        ingest_entry(
            {
                "slug": "skip-demo-hack",
                "title": "Skip Unwanted Test",
                "platform": "dorahacks",
                "spec_content": "# Spec",
                "plan_content": "# Plan",
            },
            self.tmp_root,
        )
        mark_status(
            "skip-demo-hack",
            "completed",
            self.tmp_root,
            repo_url="https://github.com/Lightofwang/CloudAgentCluster/tree/main/projects/skip-demo-hack",
        )
        proj_dir = self.tmp_root / "projects" / "skip-demo-hack"
        (proj_dir / "backend").mkdir(parents=True, exist_ok=True)
        (proj_dir / "backend" / "server.py").write_text("# dummy\n", encoding="utf-8")

        prev_pass = os.environ.get("HUB_PASSCODE")
        os.environ["HUB_PASSCODE"] = "skip-test-secret"
        try:
            auth_hash = expected_passcode_hash()

            # 1. 不删代码直接跳过：目录保留，但 run_project.py list 默认隐藏，加 include_skipped=True 可见
            skip_keep_body = (
                '<!--TRIGGER_DEV_START-->\n'
                f'{{"skip_slug": "skip-demo-hack", "delete_code": false, "auth_hash": "{auth_hash}"}}\n'
                '<!--TRIGGER_DEV_END-->'
            )
            skipped = ingest_entry(parse_issue_markdown(skip_keep_body), self.tmp_root, actor="Lightofwang", require_auth=True)
            self.assertEqual(skipped["status"], "skipped")
            self.assertTrue(bool(skipped.get("skipped_at")))
            self.assertTrue(proj_dir.exists())
            self.assertEqual([x["slug"] for x in list_projects(self.tmp_root / "projects")], [])
            self.assertEqual([x["slug"] for x in list_projects(self.tmp_root / "projects", include_skipped=True)], ["skip-demo-hack"])

            # 标记不想做后，绝不会被自动开发抢单
            self.assertIsNone(claim_next_task(self.tmp_root, worker_id="test-worker", local_only=True))

            # 2. 选择同时清理主仓库代码：projects/skip-demo-hack 被删除，但 hackathons.json 仍保留防重记录
            skip_del_body = (
                '<!--TRIGGER_DEV_START-->\n'
                f'{{"skip_slug": "skip-demo-hack", "delete_code": true, "auth_hash": "{auth_hash}"}}\n'
                '<!--TRIGGER_DEV_END-->'
            )
            cleaned = ingest_entry(parse_issue_markdown(skip_del_body), self.tmp_root, actor="Lightofwang", require_auth=True)
            self.assertFalse(proj_dir.exists())
            self.assertTrue(cleaned.get("code_deleted"))
            self.assertEqual(cleaned["repo_url"], "")
            self.assertEqual(cleaned["status"], "skipped")

            # 3. 恢复关注（因主仓库代码已被清理且 repo_url 为空，回到 pending_dev 供重新开发）
            restore_body = f'<!--TRIGGER_DEV_START-->\n{{"unarchive_slug": "skip-demo-hack", "auth_hash": "{auth_hash}"}}\n<!--TRIGGER_DEV_END-->'
            restored = ingest_entry(parse_issue_markdown(restore_body), self.tmp_root, actor="Lightofwang", require_auth=True)
            self.assertEqual(restored["status"], "pending_dev")
            self.assertEqual(restored["skipped_at"], "")
        finally:
            if prev_pass is None:
                os.environ.pop("HUB_PASSCODE", None)
            else:
                os.environ["HUB_PASSCODE"] = prev_pass


if __name__ == "__main__":
    unittest.main()
