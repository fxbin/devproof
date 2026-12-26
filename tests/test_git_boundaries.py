# [INPUT]: 临时仓库、关联工作树和历史笔记。
# [OUTPUT]: 验证 Git 检查、决策历史和旧流程退出。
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
    def test_missing_notes_tree_is_ok(self) -> None:
        report = verify_agent_notes.verify_agent_notes(
            state_root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        )
        self.assertTrue(report["ok"])
        self.assertEqual(0, report["note_count"])
        self.assertIn(".agents/notes", report["notes_root"])

    def test_valid_note_passes_and_broken_link_fails(self) -> None:
        with make_tempdir() as tempdir:
            root = Path(tempdir)
            note_dir = root / ".agents" / "notes" / "implemented" / "process"
            note_dir.mkdir(parents=True)
            good = note_dir / "2026-09-26-sample-decision.md"
            good.write_text(
                "# Agent Note: Sample\n\nStatus: implemented\n\n## Decision\nok\n",
                encoding="utf-8",
            )
            report = verify_agent_notes.verify_agent_notes(state_root=root)
            self.assertTrue(report["ok"], report["problems"])
            bad = note_dir / "2026-09-26-bad-link.md"
            bad.write_text(
                "# Agent Note: Bad\n\nStatus: implemented\n\n"
                "See [missing](../../missing-doc.md).\n",
                encoding="utf-8",
            )
            report = verify_agent_notes.verify_agent_notes(state_root=root)
            self.assertFalse(report["ok"])
            self.assertTrue(any("broken link" in p for p in report["problems"]))

    def test_path_and_status_and_index_rules(self) -> None:
        with make_tempdir() as tempdir:
            root = Path(tempdir)
            notes = root / ".agents" / "notes"
            (notes / "implemented" / "process").mkdir(parents=True)
            (notes / "INDEX.md").write_text("nope\n", encoding="utf-8")
            bad_name = notes / "implemented" / "process" / "sample.md"
            bad_name.write_text("Status: implemented\n", encoding="utf-8")
            no_status = notes / "implemented" / "process" / "2026-09-26-no-status.md"
            no_status.write_text("# Agent Note: X\n\n## Decision\ny\n", encoding="utf-8")
            bad_class = notes / "implemented" / "made-up-class"
            bad_class.mkdir()
            (bad_class / "2026-09-26-thing.md").write_text(
                "Status: implemented\n", encoding="utf-8"
            )
            report = verify_agent_notes.verify_agent_notes(state_root=root)
            self.assertFalse(report["ok"])
            joined = "\n".join(report["problems"])
            self.assertIn("INDEX.md is forbidden", joined)
            self.assertIn("invalid file name", joined)
            self.assertIn("missing Status", joined)
            self.assertIn("unknown class", joined)

    def test_worktree_shadow_notes_tree_fails_closed(self) -> None:
        with make_tempdir() as tempdir:
            root = Path(tempdir)
            execution = root / "linked"
            (execution / ".agents" / "notes" / "implemented").mkdir(parents=True)
            report = verify_agent_notes.verify_agent_notes(
                repo_root=execution,
                state_root=root,
            )
            # resolve_repository_roots on a non-git path falls back to execution
            # root; force the shadow comparison via explicit roots.
            if report["execution_root"] != report["state_root"]:
                self.assertFalse(report["ok"])
                self.assertTrue(any("second notes tree" in p for p in report["problems"]))

    def test_vidt_pointer_missing_is_warning_not_failure(self) -> None:
        with make_tempdir() as tempdir:
            root = Path(tempdir)
            note_dir = root / ".agents" / "notes" / "implemented" / "verification"
            note_dir.mkdir(parents=True)
            (note_dir / "2026-09-26-local-pointer.md").write_text(
                "# Agent Note: Local\n\nStatus: implemented\n\n"
                "Evidence at `.vidt/evidence/completion-evidence.json`.\n\n"
                "See [local](../../../.vidt/evidence/completion-evidence.json).\n",
                encoding="utf-8",
            )
            report = verify_agent_notes.verify_agent_notes(state_root=root)
            self.assertTrue(report["ok"], report["problems"])
            self.assertTrue(any("local state pointer" in w for w in report["warnings"]))
            # Untracked is not the same as ignored; only absence of tracking is required.

    def test_tracked_vidt_fails_closed(self) -> None:
        with make_tempdir() as tempdir:
            root = Path(tempdir)
            subprocess.run(["git", "init"], cwd=str(root), check=True, capture_output=True)
            (root / ".vidt" / "metrics").mkdir(parents=True)
            (root / ".vidt" / "metrics" / "decision-log.jsonl").write_text("{}\n", encoding="utf-8")
            subprocess.run(["git", "add", "-f", ".vidt"], cwd=str(root), check=True, capture_output=True)
            report = verify_agent_notes.verify_agent_notes(repo_root=root, state_root=root)
            self.assertFalse(report["ok"])
            self.assertTrue(any("must not be git-tracked" in p for p in report["problems"]))

    def test_git_guardrail_g1_verifies_agent_notes_only_when_present_and_blocks_staged_vidt(self) -> None:
        with make_tempdir() as tempdir:
            root = Path(tempdir)
            subprocess.run(["git", "init"], cwd=str(root), check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(root), check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Test User"], cwd=str(root), check=True, capture_output=True)
            (root / "README.md").write_text("# init\n", encoding="utf-8")
            subprocess.run(["git", "add", "README.md"], cwd=str(root), check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "chore: init"], cwd=str(root), check=True, capture_output=True)
            (root / "app.py").write_text("print('ok')\n", encoding="utf-8")
            subprocess.run(["git", "add", "app.py"], cwd=str(root), check=True, capture_output=True)

            # 1) No .agents/notes -> zero-overhead skip
            stage_res = guardrail.validate_stage(repo=root, stage="G1", commit_message=None, max_staged_files=20)
            self.assertEqual({"checked": False, "ok": True}, stage_res["details"]["agent_notes"])

            # 2) Staged .vidt -> blocked by G1
            (root / ".vidt" / "metrics").mkdir(parents=True)
            (root / ".vidt" / "metrics" / "decision-log.jsonl").write_text("{}\n", encoding="utf-8")
            subprocess.run(["git", "add", "-f", ".vidt/metrics/decision-log.jsonl"], cwd=str(root), check=True, capture_output=True)
            with self.assertRaisesRegex(RuntimeError, r"Local task state must not be git-staged"):
                guardrail.validate_stage(repo=root, stage="G1", commit_message=None, max_staged_files=20)
            subprocess.run(["git", "rm", "--cached", ".vidt/metrics/decision-log.jsonl"], cwd=str(root), check=True, capture_output=True)

            # 3) Broken .agents/notes -> fail closed
            note_dir = root / ".agents" / "notes" / "implemented" / "process"
            note_dir.mkdir(parents=True)
            bad_note = note_dir / "2026-11-15-broken-note.md"
            bad_note.write_text("# Agent Note: Broken\n\nStatus: implemented\n\nSee [missing](../../missing.md).\n", encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, r"Agent Notes check failed.*broken link"):
                guardrail.validate_stage(repo=root, stage="G1", commit_message=None, max_staged_files=20)

            # 4) Valid .agents/notes -> checked and passes
            bad_note.write_text("# Agent Note: Valid\n\nStatus: implemented — keep guardrail simple\n\n## Decision\nok\n", encoding="utf-8")
            stage_ok = guardrail.validate_stage(repo=root, stage="G1", commit_message=None, max_staged_files=20)
            self.assertTrue(stage_ok["details"]["agent_notes"]["checked"])
            self.assertEqual(1, stage_ok["details"]["agent_notes"]["note_count"])

    def test_cli_requires_explicit_target_repo(self) -> None:
        script = SKILL_DIR / "scripts" / "verify_agent_notes.py"
        proc = subprocess.run(
            [sys.executable, str(script), "--pretty"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(1, proc.returncode)
        self.assertIn("--repo-root", proc.stdout + proc.stderr)

    def test_unexpected_root_entries_and_status_mismatch_fail(self) -> None:
        with make_tempdir() as tempdir:
            root = Path(tempdir)
            notes = root / ".agents" / "notes"
            (notes / "unexpected").mkdir(parents=True)
            (notes / "unexpected" / "2026-09-26-stray.md").write_text(
                "Status: implemented\n", encoding="utf-8"
            )
            (notes / "proposed" / "process").mkdir(parents=True)
            (notes / "proposed" / "process" / "2026-09-26-wrong-status.md").write_text(
                "# Agent Note: X\n\nStatus: implemented\n", encoding="utf-8"
            )
            report = verify_agent_notes.verify_agent_notes(state_root=root)
            self.assertFalse(report["ok"])
            joined = "\n".join(report["problems"])
            self.assertIn("unexpected entry at notes root", joined)
            self.assertIn("does not match lifecycle", joined)

    @unittest.skipUnless(CAN_CREATE_SYMLINKS, "symlink creation needs privileges on this OS")
    def test_notes_root_symlink_fails(self) -> None:
        with make_tempdir() as tempdir:
            root = Path(tempdir)
            real = root / "real-notes"
            (real / "implemented" / "process").mkdir(parents=True)
            (real / "implemented" / "process" / "2026-09-26-ok.md").write_text(
                "Status: implemented\n", encoding="utf-8"
            )
            link = root / ".agents"
            link.mkdir()
            (link / "notes").symlink_to(real, target_is_directory=True)
            report = verify_agent_notes.verify_agent_notes(state_root=root)
            self.assertFalse(report["ok"])
            self.assertTrue(any("symlink" in p for p in report["problems"]))

    def test_manifest_lists_deleted_archived_note(self) -> None:
        with make_tempdir() as tempdir:
            root = Path(tempdir)
            archived = root / ".agents" / "notes" / "archived" / "process"
            archived.mkdir(parents=True)
            (root / ".agents" / "notes" / "archived" / "manifest.json").write_text(
                json.dumps(
                    {
                        "entries": [
                            {
                                "path": "archived/process/2026-01-01-gone.md",
                                "sha256": "a" * 64,
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            report = verify_agent_notes.verify_agent_notes(state_root=root)
            self.assertFalse(report["ok"])
            self.assertTrue(
                any("missing on disk" in p for p in report["problems"]),
                report["problems"],
            )

    def test_valid_archived_note_with_manifest_passes(self) -> None:
        import hashlib as _hashlib
        with make_tempdir() as tempdir:
            root = Path(tempdir)
            archived = root / ".agents" / "notes" / "archived" / "process"
            archived.mkdir(parents=True)
            note = archived / "2026-01-01-frozen-note.md"
            note.write_text(
                "# Agent Note: Frozen\n\nStatus: implemented\nArchived: 2026-01-02\n\n## Decision\nok\n",
                encoding="utf-8",
            )
            digest = _hashlib.sha256(note.read_bytes()).hexdigest()
            rel = "archived/process/2026-01-01-frozen-note.md"
            (root / ".agents" / "notes" / "archived" / "manifest.json").write_text(
                json.dumps({"entries": [{"path": rel, "sha256": digest}]}),
                encoding="utf-8",
            )
            report = verify_agent_notes.verify_agent_notes(state_root=root)
            self.assertTrue(report["ok"], report["problems"])

    def test_nonexistent_repo_root_fails_closed(self) -> None:
        missing = Path("/tmp/definitely-missing-repo-root-vidt")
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

    @unittest.skipUnless(CAN_CREATE_SYMLINKS, "symlink creation needs privileges on this OS")
    def test_class_directory_symlink_is_rejected(self) -> None:
        with make_tempdir() as tempdir:
            root = Path(tempdir)
            outside = root / "outside"
            (outside / "x").mkdir(parents=True)
            (outside / "2026-09-26-escape.md").write_text(
                "Status: implemented\n", encoding="utf-8"
            )
            notes = root / ".agents" / "notes"
            (notes / "implemented").mkdir(parents=True)
            (notes / "implemented" / "process").symlink_to(outside, target_is_directory=True)
            report = verify_agent_notes.verify_agent_notes(state_root=root)
            self.assertFalse(report["ok"])
            self.assertTrue(any("symlink" in p for p in report["problems"]))

    def test_execution_branch_staged_vidt_is_rejected(self) -> None:
        with make_tempdir() as tempdir:
            root = Path(tempdir)
            subprocess.run(["git", "init"], cwd=str(root), check=True, capture_output=True)
            subprocess.run(
                ["git", "config", "user.email", "t@t"],
                cwd=str(root), check=True, capture_output=True,
            )
            subprocess.run(
                ["git", "config", "user.name", "t"],
                cwd=str(root), check=True, capture_output=True,
            )
            (root / "README").write_text("x\n", encoding="utf-8")
            subprocess.run(["git", "add", "README"], cwd=str(root), check=True, capture_output=True)
            subprocess.run(
                ["git", "commit", "-m", "init"],
                cwd=str(root), check=True, capture_output=True,
            )
            # linked worktree with staged .vidt, main index clean
            linked = root / "linked"
            subprocess.run(
                ["git", "worktree", "add", "-b", "wip", str(linked)],
                cwd=str(root), check=True, capture_output=True,
            )
            (linked / ".vidt" / "metrics").mkdir(parents=True)
            (linked / ".vidt" / "metrics" / "decision-log.jsonl").write_text("{}\n", encoding="utf-8")
            subprocess.run(
                ["git", "add", "-f", ".vidt"],
                cwd=str(linked), check=True, capture_output=True,
            )
            report = verify_agent_notes.verify_agent_notes(repo_root=linked)
            self.assertFalse(report["ok"], report["problems"])
            self.assertTrue(any("git-tracked" in p for p in report["problems"]))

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
