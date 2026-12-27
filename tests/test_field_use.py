"""
[INPUT]: 临时工程、历史分支、交付副本和实际提问的脱敏样例。
[OUTPUT]: 经公开命令验证文件放行、分支查询和交付摘要。
[POS]: 隔离运行，不读取外部项目或历史会话。
[PROTOCOL]: Update this header on change, then check AGENTS.md
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import git_workflow_guardrail as guard


class FieldUse(unittest.TestCase):
    def setUp(self):
        self.temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = self.temp / "site"
        self.root.mkdir()
        self.git("init", "--template=", "-q", "-b", "main")
        self.base = self.commit()

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-C", self.root, "-c", "user.name=Tests", "-c", "user.email=dev@example.invalid",
             "-c", "commit.gpgsign=false", "-c", f"core.hooksPath={os.devnull}", *args],
            env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, text=True).strip()

    def write(self, name, data="example"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data, encoding="utf-8")
        self.git("add", "--", name)

    def commit(self):
        self.git("commit", "-qm", "fixture", "--allow-empty")
        return self.git("rev-parse", "HEAD")

    def cli(self, tool, *args, code=0):
        proc = subprocess.run([sys.executable, "-B", SCRIPTS / f"{tool}.py", *args],
                              capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
        return json.loads(proc.stdout)

    def gate(self, *extra, code=0):
        return self.cli("artifact_boundary_guardrail", "--repo", self.root,
                        "--base-ref", self.base, "--head-ref", "HEAD", *extra, code=code)

    def test_site_source_and_private_files(self):
        self.write("AGENTS.md", "[维护](docs/maintenance.md) [记录](docs/progress/plan.md)")
        for name in [".gitignore", ".github/pull_request_template.md", "scripts/create.mjs",
                     "templates/tool/scripts/index.cjs", "docs/maintenance.md", "docs/progress/plan.md",
                     ".agents/state/save.mjs", ".agents/evidence/result.json", "notes/草稿.md"]:
            self.write(name)
        self.commit()
        (self.root / "AGENTS.md").write_text("未提交", encoding="utf-8")
        (self.root / "SKILL.md").touch()
        self.assertEqual(set(self.gate(code=2)["artifact_boundary_gate"]["blocking_paths"]),
                         {"docs/progress/plan.md", ".agents/state/save.mjs",
                          ".agents/evidence/result.json", "notes/草稿.md"})

    def test_content_bound_exception_and_g4(self):
        self.git("checkout", "-qb", "update")
        self.write("site.config.json", "v1")
        original = self.commit()
        report = self.gate(code=2)["artifact_boundary_gate"]
        self.assertEqual(report["revision"], original)
        blob = self.git("rev-parse", "HEAD:site.config.json")
        self.assertEqual(report["changed_artifacts"][0]["blob"], blob)
        manifest = self.temp / "allow.json"
        args = ("--promotion-file", manifest)
        entry = dict(path="site.config.json", blob=blob, rationale="public locales", verifier="local review")
        def save(rev, record):
            manifest.write_text(json.dumps(dict(revision=rev, promotions=[record])), encoding="utf-8")
        for rev, record in [("", entry), (original, entry | {"blob": "0"*40}),
                            (self.base, entry), (original, entry | {"verifier": None})]:
            save(rev, record)
            self.assertFalse(self.gate(*args, code=2)["passed"])
        save(original, entry)
        self.assertTrue(self.gate(*args)["passed"])
        self.write("src/main.ts")
        self.commit()
        self.assertTrue(self.gate(*args)["passed"])
        self.assertEqual(guard.validate_artifact_boundary(self.root, manifest)["verdict"], "pass")
        self.write("site.config.json", "v2")
        self.commit()
        self.assertFalse(self.gate(*args, code=2)["passed"])
        with self.assertRaises(RuntimeError):
            guard.validate_artifact_boundary(self.root, manifest)

    def test_branch_cleanup_keeps_read_only_history(self):
        def memory(*args):
            return self.cli("project_memory", "--repo", self.root, *args)
        self.git("checkout", "-qb", "chore/cleanup")
        head = self.commit()
        body = ("state", "--task", "cleanup", "--expect", "new", "--status", "done",
                "--goal", "整理", "--done", "归档", "--evidence", "离线复测", "--next", "核对合并")
        path = self.root / memory(*body)["path"]
        before = path.read_bytes()
        self.git("checkout", "-q", "main")
        self.assertEqual(memory("show")["history"][0]["branch"], "chore/cleanup")
        self.assertIs(memory("show", "--task", "cleanup")["history"][0]["merged"], False)
        self.git("merge", "--ff-only", "chore/cleanup")
        self.git("branch", "-d", "chore/cleanup")
        data = memory("show", "--task", "cleanup")
        self.assertEqual(data["tasks"], [])
        self.assertEqual(data["state"]["status"], "history_only")
        self.assertNotIn("revision", data["state"])
        item, = data["history"]
        self.assertEqual((item["branch"], item["commit"], item["merged"]), ("chore/cleanup", head, True))
        self.assertIn("归档", item["snapshot"])
        self.assertNotIn("revision", item)
        self.assertNotEqual(self.root / memory(*body)["path"], path)
        self.assertEqual(path.read_bytes(), before)

    def test_offline_delivery_identity(self):
        folder = self.temp / "交付"
        folder.mkdir()
        page = folder / "评语.html"
        page.write_bytes(b"draft")
        args = ("verify_action", "--check", "delivery", "--delivery-dir", folder)
        first = self.cli(*args)
        self.assertEqual(first["details"]["files"][page.name], hashlib.sha256(b"draft").hexdigest())
        self.assertFalse(first["details"]["behavior_verified"])
        compare = (*args, "--expected-digest", first["details"]["digest"])
        self.assertTrue(self.cli(*compare)["allowed"])
        page.write_bytes(b"final")
        self.assertFalse(self.cli(*compare, code=1)["allowed"])
        page.write_bytes(b"draft")
        page.rename(folder / "other.html")
        self.assertFalse(self.cli(*compare, code=1)["allowed"])
        (folder / "other.html").unlink()
        self.assertFalse(self.cli(*args, code=1)["allowed"])
        (folder / "link").symlink_to(self.root)
        self.assertFalse(self.cli(*args, code=1)["allowed"])

    def test_native_handoff_discovery_is_read_only(self):
        path = self.root / ".agents/handoff/native.md"
        path.parent.mkdir(parents=True)
        path.write_text("private note", encoding="utf-8")
        result = self.cli("project_memory", "--repo", self.root, "show")
        self.assertEqual(result["handoffs"], [".agents/handoff/native.md"])
        self.assertNotIn("private note", json.dumps(result))
        self.assertFalse((self.root / ".agents/state").exists())

    def test_invalid_history_cannot_hide_current_task(self):
        folder = self.root / ".agents/state/tasks"
        folder.mkdir(parents=True)
        path = folder / "alpha-0000000000000000.md"
        path.write_text("bad", encoding="utf-8")
        out = self.cli("project_memory", "--repo", self.root, "show", "--task", "alpha")
        self.assertEqual(out["invalid_history"], [path.name])
        self.assertEqual(out["state"]["status"], "history_only")
        self.assertNotIn("revision", out["state"])

    def test_declared_inputs_are_resolved_only_in_the_committed_package(self):
        self.write("AGENTS.md", "- docs/guide.md 说明入口。\n- `docs/`：`design.md`、`audit.md`")
        self.write("website/package.json", json.dumps({"scripts": {"build": "node scripts/build.mjs"}}))
        self.write("website/scripts/build.mjs", """readFileSync(resolve('site.config.json'))
readFileSync(new URL('../docs/patterns.json',import.meta.url))
readFileSync(resolve('private/local.json'))""")
        self.write("website/scripts/unused.mjs", "readFileSync(resolve('debug.json'))")
        for file in ("docs/guide.md", "docs/audit.md", "docs/design.md", "website/docs/patterns.json",
                     "website/site.config.json", "website/private/local.json", "website/debug.json", "docs/other.md"):
            self.write(file)
        self.commit()
        (self.root / "website/scripts/build.mjs").write_text("readFileSync(resolve('debug.json'))", encoding="utf-8")
        report = self.gate(code=2)["artifact_boundary_gate"]
        self.assertEqual(set(report["blocking_paths"]), {"website/private/local.json", "website/debug.json", "docs/other.md"})
