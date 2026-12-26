# [INPUT]: 临时仓库、关联工作树和历史笔记。
# [OUTPUT]: 验证 Git 检查、本地证据、决策历史和旧流程退出。
# [POS]: 独立运行 Git 与决策边界测试。
# [PROTOCOL]: Update this header on change, then check AGENTS.md
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_DIR / "scripts"))
import git_workflow_guardrail as guardrail
import verify_agent_notes
import agent_notes


def git(*args: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        check=True,
        text=True,
        capture_output=True,
        encoding="utf-8",
    )


def configure_repo(repo: Path) -> None:
    git("config", "user.name", "Codex Test", cwd=repo)
    git("config", "user.email", "codex@example.com", cwd=repo)
    # Deterministic line endings for script-managed repos: a system-level
    # core.autocrlf=true (common on Windows) would otherwise rewrite worktree
    # files to CRLF and break `git apply` of LF patch artifacts.
    git("config", "core.autocrlf", "false", cwd=repo)
    git("config", "core.eol", "lf", cwd=repo)


@contextmanager
def make_tempdir():
    with tempfile.TemporaryDirectory(prefix="devproof-test-") as path:
        yield str(Path(path).resolve())


def _symlinks_supported() -> bool:
    # Windows refuses symlink creation without Developer Mode or elevation
    # (WinError 1314); skip symlink-rejection tests there instead of erroring.
    try:
        with tempfile.TemporaryDirectory(prefix="devproof-symlink-probe-") as tmp:
            target = Path(tmp) / "target"
            target.mkdir()
            link = Path(tmp) / "link"
            link.symlink_to(target, target_is_directory=True)
            return link.is_symlink()
    except (OSError, NotImplementedError):
        return False


CAN_CREATE_SYMLINKS = _symlinks_supported()


class GuardrailTests(unittest.TestCase):
    def test_g1_includes_staged_deletion(self) -> None:
        with make_tempdir() as tmp:
            repo = Path(tmp)
            git("init", cwd=repo)
            configure_repo(repo)
            demo_file = repo / "demo.txt"
            demo_file.write_text("base\n", encoding="utf-8")
            git("add", "demo.txt", cwd=repo)
            git("commit", "-m", "chore: init repo", cwd=repo)
            demo_file.unlink()
            git("add", "-u", cwd=repo)

            result = guardrail.validate_stage(
                repo=repo,
                stage="G1",
                commit_message=None,
                max_staged_files=20,
            )

        self.assertEqual(["demo.txt"], result["details"]["staged_files"])
        self.assertEqual(1, result["details"]["staged_count"])

    def test_g0_preserves_unstaged_status_column(self) -> None:
        with make_tempdir() as tmp:
            repo = Path(tmp)
            git("init", cwd=repo)
            configure_repo(repo)
            (repo / "demo.txt").write_text("base\n", encoding="utf-8")
            git("add", "demo.txt", cwd=repo)
            git("commit", "-m", "chore: init repo", cwd=repo)
            (repo / "demo.txt").write_text("base\nchange\n", encoding="utf-8")

            checkpoint = guardrail.get_repo_checkpoint(repo)
            result = guardrail.validate_stage(
                repo=repo,
                stage="G0",
                commit_message=None,
                max_staged_files=20,
            )

        self.assertEqual(0, checkpoint["staged_changes"])
        self.assertEqual(1, checkpoint["unstaged_changes"])
        self.assertTrue(result["passed"])

    def test_g0_blocks_preexisting_staged_changes(self) -> None:
        with make_tempdir() as tmp:
            repo = Path(tmp)
            git("init", cwd=repo)
            configure_repo(repo)
            (repo / "demo.txt").write_text("base\n", encoding="utf-8")
            git("add", "demo.txt", cwd=repo)
            git("commit", "-m", "chore: init repo", cwd=repo)
            (repo / "demo.txt").write_text("base\nchange\n", encoding="utf-8")
            git("add", "demo.txt", cwd=repo)

            with self.assertRaisesRegex(RuntimeError, "pre-existing staged changes"):
                guardrail.validate_stage(repo=repo, stage="G0", commit_message=None, max_staged_files=20)

    def test_g3_reports_when_branch_is_behind(self) -> None:
        with make_tempdir() as tmp:
            repo = Path(tmp)
            git("init", cwd=repo)
            configure_repo(repo)
            git("checkout", "-b", "main", cwd=repo)
            (repo / "demo.txt").write_text("v1\n", encoding="utf-8")
            git("add", "demo.txt", cwd=repo)
            git("commit", "-m", "feat: add demo file", cwd=repo)
            base_sha = git("rev-parse", "HEAD", cwd=repo).stdout.strip()

            git("branch", "upstream-main", cwd=repo)
            git("checkout", "upstream-main", cwd=repo)
            (repo / "demo.txt").write_text("v1\nv2\n", encoding="utf-8")
            git("add", "demo.txt", cwd=repo)
            git("commit", "-m", "fix: update demo file", cwd=repo)

            git("checkout", "main", cwd=repo)
            git("reset", "--hard", base_sha, cwd=repo)
            git("branch", "--set-upstream-to=upstream-main", "main", cwd=repo)
            result = guardrail.validate_stage(
                repo=repo,
                stage="G3",
                commit_message=None,
                max_staged_files=20,
            )

            self.assertTrue(result["passed"])
            self.assertEqual(1, result["details"]["behind"])
            self.assertTrue(result["details"]["requires_sync"])


class AgentNotesContractTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(make_tempdir()))
        git("init", "--template=", "-q", "-b", "main", cwd=self.root)
        configure_repo(self.root)
        self.folder = self.root / agent_notes.NOTES

    def verify(self):
        return verify_agent_notes.verify_agent_notes(repo_root=self.root)

    def write_note(self):
        self.folder.mkdir(parents=True)
        path = self.folder / "2026-12-15-cache.md"
        body = agent_notes.make_note("cache", "缓存", None, ("查询", "本地", "缓存", "复测"))
        path.write_text(body, encoding="utf-8")
        (self.folder / agent_notes.INDEX).write_text(agent_notes.render_index({path.name: body}), encoding="utf-8")
        return path

    def test_missing_notes_tree_is_ok(self):
        report = self.verify()
        self.assertTrue(report["ok"])
        self.assertEqual(report["note_count"], 0)
        self.assertFalse(self.folder.exists())

    def test_valid_note_and_invalid_replacement_link(self):
        path = self.write_note()
        self.assertEqual(self.verify()["note_count"], 1)
        path.write_text(agent_notes.make_note("cache", "查询", "2026-12-11-missing.md",
                                              ("查询", "本地", "缓存", "复测")), encoding="utf-8")
        self.assertFalse(self.verify()["ok"])

    def test_unrecognized_file_is_rejected(self):
        self.write_note()
        (self.folder / "extra.md").write_text("bad", encoding="utf-8")
        self.assertFalse(self.verify()["ok"])

    def test_missing_index_is_rejected(self):
        self.write_note()
        (self.folder / agent_notes.INDEX).unlink()
        self.assertFalse(self.verify()["ok"])

    def test_staged_local_state_is_rejected(self):
        folder = self.root / agent_notes.STATE
        folder.mkdir(parents=True)
        (folder / "current.md").write_text("progress", encoding="utf-8")
        git("add", "-f", "--", agent_notes.STATE, cwd=self.root)
        self.assertFalse(self.verify()["ok"])
        with self.assertRaisesRegex(RuntimeError, "Local task state"):
            guardrail.validate_g1(self.root, 10)

    def test_forced_raw_evidence_is_rejected(self):
        folder = self.root / ".agents/evidence"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "raw.json").write_text("{}", encoding="utf-8")
        git("add", "-f", "--", ".agents/evidence", cwd=self.root)
        with self.assertRaisesRegex(RuntimeError, "evidence"):
            guardrail.validate_g1(self.root, 10)

    def test_git_guardrail_checks_actual_index(self):
        (self.root / "app.py").write_text("pass", encoding="utf-8")
        git("add", "--", "app.py", cwd=self.root)
        self.assertFalse(guardrail.validate_agent_notes_if_present(self.root)["checked"])
        path = self.write_note()
        self.assertEqual(guardrail.validate_agent_notes_if_present(self.root)["note_count"], 1)
        git("add", "--", agent_notes.NOTES, cwd=self.root)
        path.unlink()
        with self.assertRaisesRegex(RuntimeError, "changed or deleted"):
            guardrail.validate_g1(self.root, 10)

    def test_cli_requires_only_explicit_repository(self):
        for args in ([], ["--state-root", str(self.root)], ["--repo-root", str(self.root), "--state-root", str(self.root)]):
            result = subprocess.run([sys.executable, "-B", verify_agent_notes.__file__, *args], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.folder.exists())

    @unittest.skipUnless(CAN_CREATE_SYMLINKS, "symlink creation needs privileges on this OS")
    def test_notes_root_symlink_fails(self):
        outside = self.root / "other"
        outside.mkdir()
        self.folder.parent.mkdir()
        self.folder.symlink_to(outside, target_is_directory=True)
        self.assertFalse(self.verify()["ok"])

    @unittest.skipUnless(CAN_CREATE_SYMLINKS, "symlink creation needs privileges on this OS")
    def test_nested_symlink_fails(self):
        self.write_note()
        (self.folder / "hidden").symlink_to(self.root, target_is_directory=True)
        self.assertFalse(self.verify()["ok"])

    def test_linked_worktree_cannot_track_progress(self):
        git("commit", "--allow-empty", "-qm", "init", cwd=self.root)
        linked = self.root / "linked"
        git("worktree", "add", "-b", "wip", str(linked), cwd=self.root)
        state = linked / agent_notes.STATE
        state.mkdir(parents=True)
        (state / "current.md").write_text("progress", encoding="utf-8")
        git("add", "-f", "--", agent_notes.STATE, cwd=linked)
        self.assertFalse(verify_agent_notes.verify_agent_notes(repo_root=linked)["ok"])

    def test_nonexistent_repo_root_fails_closed(self) -> None:
        missing = Path("/tmp/definitely-missing-devproof-repo")
        report = verify_agent_notes.verify_agent_notes(repo_root=missing)
        self.assertFalse(report["ok"])
        self.assertTrue(any("does not exist" in p for p in report["problems"]))
        script = SKILL_DIR / "scripts" / "verify_agent_notes.py"
        proc = subprocess.run(
            [sys.executable, str(script), "--repo-root", str(missing), "--pretty"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(1, proc.returncode)
        self.assertIn("does not exist", proc.stdout + proc.stderr)

    def test_retired_workflow_extras_are_unavailable(self):
        import agent_notes
        self.assertFalse(hasattr(verify_agent_notes, "note_hint"))
        self.assertFalse(hasattr(agent_notes, "adapt_hint"))
        for args in (["--print-templates"], ["--analyze-command", "git status"]):
            with self.subTest(args=args):
                run = subprocess.run([sys.executable, "-B", guardrail.__file__, *args],
                                     capture_output=True, text=True)
                self.assertEqual(run.returncode, 2)
                self.assertIn("unrecognized arguments", run.stderr)
                self.assertFalse(run.stdout)

    def test_failed_stage_preserves_index_and_only_suggests_inspection(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            def git(*args):
                return subprocess.check_output(["git", "-C", repo, *args])
            git("init", "--template=", "-q", "-b", "main")
            git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                "-c", "commit.gpgsign=false", "commit", "--allow-empty", "-qm", "base")
            (repo / "pending").write_bytes(b"unrelated")
            git("add", "--", "pending")
            before = git("ls-files", "--stage")
            run = subprocess.run([sys.executable, "-B", guardrail.__file__, "--repo", repo,
                                  "--stage", "G0"], capture_output=True)
            self.assertEqual(run.returncode, 2)
            result = json.loads(run.stdout)
            self.assertFalse(result["passed"])
            self.assertEqual(result["recovery_plan"], ["git status --short --branch", "git diff --cached --stat"])
            self.assertEqual(git("ls-files", "--stage"), before)
