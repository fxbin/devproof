"""
[INPUT]: 临时 Git 工作树、已采纳决策及任务快照。
[OUTPUT]: 验证决定对齐、历史保护、任务续接与过期写入拦截。
[POS]: 直接调用分发版入口和真实 Git。禁止访问外部服务。
[PROTOCOL]: Update this header on change, then check AGENTS.md
"""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import agent_notes as notes
import artifact_boundary_guardrail as boundary
import project_memory as memory


class MemoryTests(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(TemporaryDirectory())
        self.root = Path(tmp).resolve() / "测试 仓库"
        self.root.mkdir()
        self.git("init", "-q", "-b", "main", "--template=")
        self.folder = self.root / notes.NOTES
        self.state = self.root / notes.STATE
        self.cli = memory.parser()

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-C", str(self.root), "-c", "user.name=Tester", "-c", "user.email=test@example.invalid",
             "-c", "commit.gpgsign=false", "-c", f"core.hooksPath={os.devnull}", *args],
            env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, text=True).strip()

    def command(self, *args):
        return memory.execute(self.cli.parse_args(["--repo", str(self.root), *args]))

    def decide(self, *more):
        result = self.command("note", "--topic", "storage", "--title", "持久化选择", "--decision", "使用本地数据库",
                              "--why", "允许断网", "--alternatives", "远程数据库", "--impact", "多人写入时复议", *more)
        return self.root / result["created"]

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "fixture", "--allow-empty")
        return self.git("rev-parse", "HEAD")

    def save(self, key="a", expect="new", *extra):
        return self.command("state", "--task", key, "--goal", "存储", "--status", "active", "--done", "建表",
                            "--evidence", "仅有单测", "--next", "验证恢复", "--expect", expect, *extra)

    def test_read_only_no_initialization(self):
        for op in ("show", "check"):
            result = subprocess.run([sys.executable, "-B", str(SCRIPTS / "project_memory.py"),
                                     "--repo", str(self.root), op], check=True, capture_output=True)
            self.assertIsNone(json.loads(result.stdout)["baseline"])
        self.assertFalse((self.root / ".agents").exists())

    def test_new_decision_is_append_only(self):
        old = self.decide()
        body = old.read_bytes()
        with self.assertRaisesRegex(ValueError, "supersedes"):
            self.decide()
        new = self.decide("--supersedes", old.name, "--decision", "采用同步服务")
        self.assertNotEqual(old, new)
        self.assertEqual(old.read_bytes(), body)
        self.assertIn(old.name, new.read_text(encoding="utf-8"))
        self.assertEqual(self.command("show")["active"]["storage"], new.name)
        self.assertNotIn(old.name, (self.folder / "README.md").read_text(encoding="utf-8"))
        with self.assertRaisesRegex(ValueError, "supersedes"):
            self.decide("--supersedes", old.name)

    def test_reversal_deletion_and_staged_reversal(self):
        old = self.decide()
        self.commit()
        original = old.read_text(encoding="utf-8")
        old.write_text(original.replace("使用本地数据库", "禁用本地数据库"))
        with self.assertRaisesRegex(ValueError, "changed or deleted"):
            self.command("check")
        self.git("add", notes.NOTES)
        old.write_text(original)
        with self.assertRaisesRegex(ValueError, "changed or deleted"):
            self.command("check")
        self.git("add", notes.NOTES)
        old.unlink()
        with self.assertRaisesRegex(ValueError, "changed or deleted"):
            self.command("check")

    def test_previous_commits_and_branch_guard(self):
        old = self.decide()
        base = self.commit()
        new = self.decide("--supersedes", old.name)
        self.commit()
        self.command("--base", base, "check")
        def gate(code):
            run = subprocess.run([sys.executable, "-B", str(SCRIPTS / "artifact_boundary_guardrail.py"),
                                  "--repo", str(self.root), "--base-ref", base], capture_output=True)
            self.assertEqual(run.returncode, code, run.stdout)
            return json.loads(run.stdout)
        self.assertTrue(gate(0)["passed"])
        original = old.read_text(encoding="utf-8")
        old.write_text(original.replace("允许断网", "依赖公网"))
        self.commit()
        old.write_text(original)
        self.assertIn(old.name, gate(2)["error"])
        with self.assertRaisesRegex(ValueError, "changed or deleted"):
            self.command("--base", base, "check")
        self.assertTrue(new.exists())

    def test_two_branches_replace_same_decision(self):
        old = self.decide()
        base = self.commit()
        self.git("checkout", "-qb", "alternative")
        self.decide("--supersedes", old.name, "--decision", "改用云端")
        head = self.commit()
        self.git("checkout", "-q", "main")
        self.decide("--supersedes", old.name, "--decision", "改用同步服务")
        target = self.commit()
        _, changes = boundary.collect_changes(self.root, target, head)
        with self.assertRaisesRegex(ValueError, "conflicting"):
            boundary.check_branch_notes(self.root, base, head, changes, target)

    def test_same_filename_edit_invalidates_linked_revision(self):
        old = self.decide()
        state = self.save("a", "new", "--topic", "storage")
        old.write_text(old.read_text(encoding="utf-8").replace("允许断网", "依赖网络"))
        self.assertTrue(self.command("show", "--task", "a")["state"]["stale"])
        with self.assertRaisesRegex(ValueError, "state changed"):
            self.save("a", state["revision"])

    def test_done_cli_detects_same_head_dirty_edit_and_rejects_old_revision(self):
        path = self.root / "入口 脚本.py"
        path.write_bytes(b"base")
        head = self.commit()
        path.write_bytes(b"good")

        def cli(*args, expected=0):
            cmd = [sys.executable, "-B", str(SCRIPTS / "project_memory.py"), "--repo", str(self.root)]
            proc = subprocess.run([*cmd, *args], capture_output=True)
            self.assertEqual(proc.returncode, expected, proc.stdout + proc.stderr)
            return json.loads(proc.stdout)

        args = ("state", "--task", "cli", "--status", "done", "--goal", "命令行", "--done", "已修复",
                "--evidence", "通过", "--next", "无", "--expect")
        saved = cli(*args, "new")
        self.assertFalse(saved["stale"])
        record = self.root / saved["path"]
        previous = record.read_bytes()
        index = self.root / ".git/index"
        index_bytes = index.read_bytes()
        path.write_bytes(b"oops")
        stale = cli("show", "--task", "cli")["state"]
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.assertTrue(stale["stale"])
        self.assertEqual(stale["stale_reasons"], ["worktree"])
        self.assertNotEqual(saved["revision"], stale["revision"])
        self.assertIn("state changed", cli(*args, saved["revision"], expected=2)["error"])
        self.assertEqual(index.read_bytes(), index_bytes)
        self.assertEqual(record.read_bytes(), previous)
        self.assertFalse(cli(*args, stale["revision"])["stale"])

    def test_untracked_ignored_and_other_progress_are_distinct(self):
        (self.root / ".gitignore").write_bytes(b"*.log\n")
        self.commit()
        saved = self.save("a", "new", "--status", "done")
        self.save("b")
        (self.root / "local.log").write_bytes(b"ignore")
        self.assertEqual(self.command("show", "--task", "a")["state"], saved)
        src = self.root / "new file.py"
        src.write_bytes(b"one")
        state = self.command("show", "--task", "a")["state"]
        self.assertTrue(state["stale"])
        seen = self.save("a", state["revision"], "--status", "done")
        src.write_bytes(b"two")
        self.assertTrue(self.command("show", "--task", "a")["state"]["stale"])
        src.write_bytes(b"one")
        self.assertEqual(seen, self.command("show", "--task", "a")["state"])
        src.unlink()
        self.assertTrue(self.command("show", "--task", "a")["state"]["stale"])

    def test_symlink_fingerprints_target_name_without_reading_target(self):
        outside = self.root.parent / "outside"
        outside.write_bytes(b"first")
        link = self.root / "link"
        try:
            link.symlink_to(outside)
        except OSError:
            self.skipTest("symlinks unavailable")
        saved = self.save()
        outside.write_bytes(b"second")
        self.assertEqual(self.command("show", "--task", "a")["state"], saved)
        link.unlink()
        link.symlink_to(self.root.parent / "missing")
        self.assertTrue(self.command("show", "--task", "a")["state"]["stale"])

    def test_dirty_nested_repository_cannot_claim_a_fresh_baseline(self):
        nested = self.root / "nested"
        self.git("init", "-q", "--template=", str(nested))
        (nested / "work").write_bytes(b"new")
        result = self.save()
        self.assertTrue(result["stale"])
        self.assertIn("worktree_unknown", result["stale_reasons"])

    def test_tracked_deletion_and_restoration(self):
        code = self.root / "code"
        code.write_bytes(b"base")
        self.commit()
        saved = self.save()
        code.unlink()
        self.assertTrue(self.command("show", "--task", "a")["state"]["stale"])
        code.write_bytes(b"base")
        self.assertEqual(saved, self.command("show", "--task", "a")["state"])

    def test_staged_only_change_with_same_working_bytes(self):
        src = self.root / "file"
        src.write_bytes(b"base")
        self.commit()
        src.write_bytes(b"one")
        self.git("add", "--", src.name)
        src.write_bytes(b"same")
        saved = self.save("a", "new", "--status", "done")
        src.write_bytes(b"two")
        self.git("add", "--", src.name)
        src.write_bytes(b"same")
        state = self.command("show", "--task", "a")["state"]
        self.assertTrue(state["stale"])
        self.assertNotEqual(saved["revision"], state["revision"])

    def test_legacy_checkpoint_is_readable_but_needs_recheck(self):
        saved = self.save("a", "new", "--status", "done")
        path = self.root / saved["path"]
        old = b"".join(line for line in path.read_bytes().splitlines(True)
                       if not line.startswith(b"Worktree: "))
        path.write_bytes(old)
        result = self.command("show", "--task", "a")["state"]
        self.assertTrue(result["stale"])
        self.assertEqual(result["stale_reasons"], ["worktree_unknown"])
        self.assertEqual(path.read_bytes(), old)
        self.assertFalse(self.save("a", result["revision"])["stale"])

    def test_crlf_commit_and_index(self):
        (self.root / ".gitattributes").write_text("*.md -text\n")
        self.decide()
        for entry in self.folder.glob("*.md"):
            entry.write_bytes(entry.read_text(encoding="utf-8").replace("\n", "\r\n").encode())
        self.commit()
        self.assertFalse(self.command("check")["pending"])

    def test_invalid_graph(self):
        a, b, c = [f"2026-12-01-{x}.md" for x in "abc"]
        def record(parent=None, topic="storage"):
            return notes.make_note(topic, "标题", parent, ("决定", "原因", "备选", "代价"))
        for graph in [{a: record(b)}, {a: record(b), b: record(a)}, {a: record(), b: record()},
                      {a: record(), b: record(a), c: record(a)}, {a: record(), b: record(a, "other")}]:
            with self.subTest(graph=graph), self.assertRaises(ValueError):
                notes.resolve(graph)

    def test_existing_authority_and_legacy(self):
        adr = self.root / "docs/adr"
        adr.mkdir(parents=True)
        self.assertEqual(self.command("show")["sources"], ["docs/adr"])
        with self.assertRaisesRegex(ValueError, "existing decision source"):
            self.decide()
        self.assertFalse(self.folder.exists())
        adr.rmdir()
        legacy = self.folder / "implemented/architecture/2026-12-15-ocr.md"
        legacy.parent.mkdir(parents=True)
        legacy.write_text("# OCR\nStatus: implemented — 已采用\n")
        self.assertTrue(self.command("show")["legacy"])
        self.assertEqual(boundary.classify_path(self.root, legacy.relative_to(self.root).as_posix())[0],
                         "durable-repository-truth")
        with self.assertRaises(ValueError):
            self.decide()
        self.assertFalse((self.folder / "README.md").exists())

    def test_tasks_survive_other_updates_and_reject_old_revision(self):
        a = self.save()
        b = self.save("b")
        self.save("a", a["revision"], "--status", "done")
        with self.assertRaisesRegex(ValueError, "state changed"):
            self.save("a", a["revision"])
        self.assertEqual(b, self.command("show", "--task", "b")["state"])
        self.assertEqual(self.command("show")["tasks"], ["a", "b"])
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertFalse(self.folder.exists())

    def test_linked_decision_change_invalidates_previous_read(self):
        old = self.decide()
        a = self.save("a", "new", "--topic", "storage")
        self.decide("--supersedes", old.name, "--decision", "新的选择")
        fresh = self.command("show", "--task", "a")
        self.assertTrue(fresh["state"]["stale"])
        self.assertIn("新的选择", fresh["decision"])
        with self.assertRaises(ValueError):
            self.save("a", a["revision"])
        self.assertEqual(self.save("a", fresh["state"]["revision"])["topic"], "storage")

    def test_branch_and_worktree_isolation(self):
        self.commit()
        a = self.save()
        self.commit()
        self.assertTrue(self.command("show", "--task", "a")["state"]["stale"])
        with self.assertRaises(ValueError):
            self.save("a", a["revision"])
        self.git("checkout", "-qb", "other")
        self.assertEqual(self.command("show")["tasks"], [])
        self.save()
        peer = self.root.parent / "peer"
        self.git("worktree", "add", "--detach", str(peer), "HEAD")
        self.assertEqual(memory.inspect(peer)[1]["active"], {})
        self.assertFalse((peer / notes.STATE).exists())
        self.git("checkout", "-q", "main")
        self.assertEqual(len(self.command("show")["tasks"]), 1)

    def test_explicit_repository_ignores_ambient_git(self):
        from unittest.mock import patch
        import verify_agent_notes
        import git_workflow_guardrail as guard
        self.decide()
        self.commit()
        other = self.root.parent / "other"
        self.git("init", "-q", "--template=", str(other))
        with patch.dict(os.environ, {"GIT_DIR": str(self.root / ".git"), "GIT_WORK_TREE": str(self.root)}):
            result = memory.execute(self.cli.parse_args(["--repo", str(other), "show", "--topic", "storage"]))
            self.assertIsNone(result["decision"])
            self.assertEqual(Path(result["notes_root"]), other / notes.NOTES)
            self.assertEqual(verify_agent_notes.verify_agent_notes(repo_root=other)["note_count"], 0)
            self.assertFalse(guard.validate_agent_notes_if_present(other)["checked"])

    def test_single_branch_archive_and_proposal(self):
        import hashlib
        first = self.folder / "archived/process/2026-12-01-a.md"
        second = self.folder / "implemented/process/2026-12-02-b.md"
        draft = self.folder / "proposed/process/2026-12-03-c.md"
        for file in (first, second, draft):
            file.parent.mkdir(parents=True)
        original = "# A\nStatus: Implemented — ok\n"
        first.write_text(original + "Archived: 2026-12-04\n")
        second.write_text(original)
        draft.write_text("Status: proposed — v1\n")
        def manifest():
            entries = [{"path": path.relative_to(self.folder).as_posix(), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
                       for path in sorted(first.parent.glob("*.md"))]
            (first.parent.parent / "manifest.json").write_text(json.dumps({"entries": entries}))
        manifest()
        base = self.commit()
        self.git("checkout", "-qb", "feature")
        second.rename(first.parent / second.name)
        (first.parent / second.name).write_text(original + "Archived: 2026-12-05\n")
        draft.write_text("Status: proposed — v2\n")
        manifest()
        head = self.commit()
        self.git("checkout", "-q", "main")
        draft.with_name("2026-12-04-d.md").write_text("Status: proposed — other\n")
        target = self.commit()
        _, changes = boundary.collect_changes(self.root, target, head)
        boundary.check_branch_notes(self.root, base, head, changes, target)
        with self.assertRaisesRegex(ValueError, "invalid legacy status"):
            notes.validate({second.relative_to(self.folder).as_posix(): "Status: rejected — no\n\nStatus: implemented\n"})

    def linked_notes(self):
        self.commit()
        peer = self.root.parent / "linked"
        self.git("worktree", "add", "-qb", "task", str(peer), "HEAD")
        folder = peer / notes.NOTES
        folder.mkdir(parents=True)
        name = "2026-01-01-storage.md"
        body = notes.make_note("storage", "存储", None, ("本地", "离线", "远程", "联机后复议"))
        (folder / name).write_text(body, encoding="utf-8")
        (folder / notes.INDEX).write_text(notes.render_index({name: body}), encoding="utf-8")
        return peer, name

    def test_peer_decisions_preview_then_explicit_adoption(self):
        peer, name = self.linked_notes()
        main = self.root
        original = memory.working_notes(peer)
        self.root = peer
        preview = self.command("show", "--topic", "storage")
        self.assertIsNone(preview["decision"])
        self.assertEqual(preview["reconciliation"]["additions"], [name])
        self.assertEqual(preview["pending_decision"], original[name])
        self.assertFalse((main / notes.NOTES).exists())
        self.assertFalse((peer / notes.STATE).exists())
        with self.assertRaisesRegex(ValueError, "reconcile"):
            self.save()
        self.assertFalse((peer / notes.STATE).exists())
        token = preview["reconciliation"]["revision"]
        with self.assertRaisesRegex(ValueError, "changed"):
            self.command("reconcile", "--expect", "wrong")
        self.assertFalse((main / notes.NOTES).exists())
        self.command("reconcile", "--expect", token)
        self.assertEqual(memory.working_notes(main), original)
        self.assertEqual(memory.working_notes(peer), original)
        self.assertEqual(self.command("show", "--topic", "storage")["decision"], original[name])
        self.assertNotIn("reconciliation", self.command("show"))
        self.assertFalse(self.save("a", "new", "--topic", "storage")["stale"])
        self.assertFalse((main / notes.STATE).exists())
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "")

    def test_reconciliation_blocks_changed_or_conflicting_decisions(self):
        peer, name = self.linked_notes()
        main = self.root
        self.root = peer
        token = self.command("show")["reconciliation"]["revision"]
        folder = peer / notes.NOTES
        body = (folder / name).read_text(encoding="utf-8")
        (folder / name).write_text(body.replace("离线", "断网"), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "changed"):
            self.command("reconcile", "--expect", token)
        self.assertFalse((main / notes.NOTES).exists())
        self.root = main
        self.decide()
        before = memory.working_notes(main)
        self.root = peer
        with self.assertRaisesRegex(ValueError, "multiple active|conflict"):
            self.command("show")
        self.assertEqual(memory.working_notes(main), before)

    def test_shared_decisions_local_progress(self):
        import verify_agent_notes
        original = self.decide()
        self.commit()
        peer = self.root.parent / "peer"
        self.git("worktree", "add", "-qb", "task", str(peer), "HEAD")
        primary = self.root
        self.root = peer
        try:
            with self.assertRaisesRegex(ValueError, "main worktree"):
                self.decide("--supersedes", original.name)
            self.save()
            self.assertEqual(self.command("show")["tasks"], ["a"])
        finally:
            self.root = primary
        self.assertEqual(self.command("show")["tasks"], [])
        current = self.decide("--supersedes", original.name)
        self.assertEqual(memory.inspect(peer)[1]["active"]["storage"], current.name)
        self.assertTrue(verify_agent_notes.verify_agent_notes(repo_root=peer)["ok"])
        (peer / notes.NOTES / original.name).unlink()
        self.assertFalse(verify_agent_notes.verify_agent_notes(repo_root=peer)["ok"])

    def test_git_stage_detects_missing_last_decision(self):
        import git_workflow_guardrail as guard
        self.decide()
        self.commit()
        self.git("rm", "-qr", "--", notes.NOTES)
        with self.assertRaisesRegex(RuntimeError, "changed or deleted decision"):
            guard.validate_g1(self.root, 10)

    def test_legacy_decision_cannot_be_rewritten(self):
        legacy = self.folder / "implemented/architecture/2026-12-15-storage.md"
        legacy.parent.mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "legacy"):
            self.decide()
        legacy.write_text("# 存储\nStatus: implemented — 已采用\n")
        self.commit()
        legacy.write_text("# 新存储\nStatus: implemented — 已采用\n")
        with self.assertRaisesRegex(ValueError, "changed or deleted decision"):
            self.command("check")

    def test_unowned_and_ignored_files(self):
        self.state.mkdir(parents=True)
        other = self.state / "other.md"
        other.write_text("unrelated")
        with self.assertRaises(ValueError):
            self.save()
        self.assertFalse((self.state / ".gitignore").exists())
        (self.root / ".gitignore").write_text("*.md\n")
        with self.assertRaisesRegex(ValueError, "ignored"):
            self.decide()
        self.assertEqual(other.read_text(encoding="utf-8"), "unrelated")

    def test_tracked_state_and_promotion_rejected(self):
        a = self.save()
        path = a["path"]
        self.git("add", "-f", path)
        with self.assertRaisesRegex(ValueError, "tracked"):
            self.command("check")
        self.assertFalse(boundary.evaluate_gate(self.root, [{"path": path}], {path: {"rationale": "test"}})["passed"])

    def test_paths_and_links(self):
        with self.assertRaises(ValueError):
            self.save("../escape")
        with self.assertRaises(ValueError):
            self.decide("--topic", "../other")
        peer = self.root.parent / "outside"
        peer.mkdir()
        link = self.root / ".agents"
        if link.exists():
            link.rmdir()
        try:
            link.symlink_to(peer, target_is_directory=True)
        except OSError:
            return
        with self.assertRaises(ValueError):
            self.save()
        self.assertFalse(any(peer.iterdir()))
