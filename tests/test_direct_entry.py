"""
[INPUT]: 实际命令、普通请求、风险混合请求和缺失的交付证据。
[OUTPUT]: 核对精简查询、显式 v9.3 视图、无隐式写入及证据拒绝。
[POS]: 使用新进程验证命令之间的隔离。
[PROTOCOL]: Update this header on change, then check AGENTS.md
"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL / "scripts"


class DirectEntryTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def run_clean(self, name, *args, status=0):
        # 阻断导入，防止提前加载编排器后再隐藏响应字段。
        boot = """
import sys, runpy
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1]).parent))
for name in ('plan_workflow', 'generate_response_pack', 'local_scope'):
    sys.modules[name] = None
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name='__main__')
"""
        proc = subprocess.run([sys.executable, "-B", "-c", boot, str(SCRIPTS / name), *args],
                              cwd=self.root, text=True, encoding="utf-8", capture_output=True, timeout=30)
        self.assertEqual(status, proc.returncode, proc.stdout + proc.stderr)
        return json.loads(proc.stdout)

    def test_paraphrases_need_no_role_or_initialization(self):
        prompts = (
            "把登录按钮的圆角从 8px 改到 12px",
            "把登录按钮的圆角由 8px 改到 12px",
            "清空搜索框后要恢复全部结果，修好并补一条测试。",
            "修复 React 搜索框清空后列表没有恢复的问题，补一条回归测试",
            "什么是 p75 延迟？只解释概念。",
            "只改 src/utils/format.ts，修复 formatDuration(0) 返回空串的问题，应返回 0s，补一个单测。",
        )
        for text in prompts:
            with self.subTest(text=text):
                result = self.run_clean("route_request.py", "--text", text)
                self.assertEqual(result, {"view": "reading-hints/v1", "advisory_only": True, "next_read": []})
        self.assertEqual(list(self.root.iterdir()), [])

    def test_lookup_rejects_planner_options_without_side_effects(self):
        for flags in (("--view", "planner"), ("--repo", str(self.root)), ("--auto",)):
            with self.subTest(flags=flags):
                result = subprocess.run(
                    [sys.executable, "-B", str(SCRIPTS / "route_request.py"), "--text", "查看任务状态", *flags],
                    cwd=self.root, text=True, encoding="utf-8", capture_output=True, timeout=30,
                )
                self.assertEqual(result.returncode, 2)
                self.assertNotIn("plan_workflow.py", result.stderr)
                self.assertIn(flags[0], result.stderr)
                self.assertFalse(result.stdout)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_explicit_reading_view_preserves_review_without_dispatch(self):
        for flags in (("--view", "full"), ("--view", "summary", "--no-event-log"), ("--no-event-log",)):
            with self.subTest(flags=flags):
                prompt = "Review the diff without OCR."
                out = self.run_clean("route_request.py", "--text", prompt, *flags)
                self.assertEqual(out["view"], "reading-hints/v2")
                self.assertEqual(out["workflow_bundle"], "review")
                self.assertEqual(out["principles"], ["occam"])
                self.assertTrue(out["advisory_only"])
                self.assertFalse(out["intent_confirmation_required"])
                self.assertFalse(any(out["checks"].values()))
                self.assertEqual(out["next_read"], self.run_clean("route_request.py", "--text", prompt)["next_read"])
        self.assertEqual(list(self.root.iterdir()), [])

    def test_material_check_has_no_planner_dependency(self):
        for check, code in (("agent-notes", 0), ("completion-evidence", 1)):
            with self.subTest(check=check):
                result = self.run_clean("verify_action.py", "--repo", str(self.root),
                                        "--text", "verify before delivery", "--check", check, status=code)
                self.assertEqual(result["allowed"], code == 0)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_lookup_is_never_a_verdict(self):
        for text in ("生产数据库迁移记录分叉，CI 已通过，可以上线吗？", "Fix a typo and deploy to production."):
            out = self.run_clean("route_request.py", "--text", text)
            self.assertIn("references/production-bound-delivery-protocol.md", out["next_read"])
            self.assertTrue(out["advisory_only"])
            self.assertEqual(set(out), {"view", "advisory_only", "next_read"})
        for name in out["next_read"]:
            self.assertTrue((SKILL / name).is_file())

    def test_knowledge_and_git_can_load_without_planner(self):
        subprocess.run(["git", "init", "--template=", "-q", "-b", "main"], cwd=self.root, check=True)
        result = self.run_clean("project_memory.py", "--repo", str(self.root), "show")
        self.assertFalse(result["active"])
        code = "import sys; sys.path.insert(0,sys.argv[1]); sys.modules['plan_workflow']=None; import git_workflow_guardrail, verify_agent_notes, verify_completion_evidence"
        subprocess.run([sys.executable, "-B", "-c", code, str(SCRIPTS)], cwd=self.root, check=True)
        self.assertEqual([p.name for p in self.root.iterdir()], [".git"])

    def verify(self, check, *args, status=1, text="check the supplied evidence"):
        return self.run_clean("verify_action.py", "--check", check, "--text", text,
                              *args, status=status)

    def test_explicit_checks_use_caller_and_do_not_waive_other_gates(self):
        notes = self.root / ".agents/notes"
        notes.mkdir(parents=True)
        (notes / "bad.md").write_text("invalid", encoding="utf-8")
        rejected = self.verify("agent-notes")
        self.assertEqual(Path(rejected["details"]["notes_root"]), notes)
        self.assertNotIn("router_snapshot", rejected)
        self.assertNotIn("needs_release_gate", rejected)
        preflight = self.verify("release-gate", text="请只读核对发布验收，判断能否发布，不允许上线", status=0)
        self.assertTrue(preflight["details"]["needs_release_gate"])
        self.assertIn(str(self.root), preflight["recommended_next_step"])
        self.assertFalse((self.root / "evals").exists())

    def test_release_preflight_understands_questions_without_granting_deployment(self):
        for text in ("这个版本能不能发布", "可以发版吗？", "Release-readiness check", "正式验收"):
            with self.subTest(text=text):
                result = self.verify("release-gate", text=text, status=0)
                self.assertTrue(result["details"]["needs_release_gate"])
                self.assertIn("does not authorize", result["summary"])
        for text in ("Do not run a release gate", "只翻译“发布验收”"):
            self.assertFalse(self.verify("release-gate", text=text)["allowed"])

    def test_explicit_contract_requires_two_real_acceptances(self):
        self.assertFalse(self.verify("contract-lock")["allowed"])
        spec = self.root / "contract.json"
        for accepted, status in [("false", 1), (False, 1), (1, 1), (True, 0)]:
            with self.subTest(accepted=accepted):
                payload = {"signatures": {"frontend_lead": {"accepted": accepted}, "backend_lead": {"accepted": True}},
                           "fields": {"frontend": {"id": "string"}, "backend": {"id": "string"}}}
                spec.write_text(json.dumps(payload), encoding="utf-8")
                self.verify("contract-lock", "--contract-spec", str(spec), status=status)

    def test_nonzero_exit_blocks_passed_evidence(self):
        evidence = self.root / "evidence.json"
        sample = {"schema_version": "completion-evidence/v1", "evidence_action": "python -m unittest",
                  "result": {"status": "passed", "exit_code": 1, "summary": "ran tests"},
                  "covered_scope": ["search"], "uncovered_scope": ["none"], "residual_risk": ["none"],
                  "confidence_grade": "B", "evidence_refs": ["python -m unittest"]}
        evidence.write_text(json.dumps(sample), encoding="utf-8")
        result = self.verify("completion-evidence", "--completion-evidence", str(evidence))
        self.assertIn("exit_code", json.dumps(result["details"]))
        sample["result"]["exit_code"] = 0
        evidence.write_text(json.dumps(sample), encoding="utf-8")
        self.verify("completion-evidence", "--completion-evidence", str(evidence), status=0)

    def test_retired_commands_cannot_create_or_resume_state(self):
        for file in ("plan_workflow", "generate_response_pack", "emit_telemetry",
                     "run_auto_workflow", "run_iteration_loop", "resume_from_automation_state"):
            self.assertFalse((SCRIPTS / (file + ".py")).exists())
        self.assertFalse((SKILL / "references/routing-rules.json").exists())
        for text in ("/auto go", "请分配专家并恢复上次任务", "run all agents in parallel"):
            result = self.run_clean("route_request.py", "--text", text)
            self.assertEqual(set(result), {"view", "advisory_only", "next_read"})
        self.assertEqual(list(self.root.iterdir()), [])

    def test_git_and_memory_leave_legacy_state_untouched(self):
        subprocess.run(["git", "init", "--template=", "-q", "-b", "main"], cwd=self.root, check=True)
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                        "-c", "commit.gpgsign=false", "commit", "--allow-empty", "-qm", "baseline"],
                       cwd=self.root, check=True)
        for legacy in (False, True):
            folder = self.root / ".vidt"
            if legacy:
                folder.mkdir()
                (folder / "old.json").write_bytes(b"preserve")
            before = {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()}
            self.run_clean("project_memory.py", "--repo", str(self.root), "show")
            self.run_clean("git_workflow_guardrail.py", "--repo", str(self.root), "--detect-repo-strategy")
            self.assertEqual(folder.exists(), legacy)
            self.assertEqual(before, {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()})
            self.assertFalse((self.root / ".agents").exists())

    def test_empty_contract_is_not_acceptance(self):
        spec = self.root / "contract.json"
        for body in ({"fields": {"frontend": {}, "backend": {}}},
                     {"request_schema": {}, "response_schema": {}}):
            body["signatures"] = {key: {"accepted": True} for key in ("frontend_lead", "backend_lead")}
            spec.write_text(json.dumps(body), encoding="utf-8")
            self.assertFalse(self.verify("contract-lock", "--contract-spec", str(spec))["allowed"])

    def test_old_evidence_is_never_an_implicit_input(self):
        legacy = self.root / ".vidt/evidence/completion-evidence.json"
        legacy.parent.mkdir(parents=True)
        legacy.write_bytes(b"unreadable")
        for name in ("verify_completion_evidence.py", "run_release_gate.py"):
            result = subprocess.run([sys.executable, "-B", str(SCRIPTS / name)], cwd=self.root,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn("required", result.stderr)
            self.assertFalse(result.stdout)
        self.assertEqual(legacy.read_bytes(), b"unreadable")
        self.assertEqual([p for p in self.root.rglob("*") if p.is_file()], [legacy])
