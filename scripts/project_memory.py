#!/usr/bin/env python3
"""
[INPUT]: 当前工作树的 Git 摘要、决策索引和带修订号的任务快照。
[OUTPUT]: 只读列出跨分支历史及项目交接入口。按修订号追加决定或更新当前分支进度。
[POS]: 决策读取主工作树，进度仅写任务工作树。拦截已跟踪的进度和原始证据。
[PROTOCOL]: Update this header on change, then check AGENTS.md
"""
import argparse
from contextlib import contextmanager
from datetime import date, datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile

if __name__ == "__main__":
    sys.dont_write_bytecode = True
import agent_notes as notes
from agent_notes import require, field, slug
from artifact_boundary_guardrail import protect_history, resolve_commit, run_git, stored_notes

SOURCES = ("docs/adr", "docs/adrs", "adr", "adrs", "docs/decisions")
TASK_MARK = "<!-- DevProof Agent State -->"


def safe(root, relative):
    node = root
    for part in Path(relative).parts:
        require(part not in (".", "..") and not Path(part).is_absolute(), "invalid relative path")
        node /= part
        require(not node.is_symlink(), f"refusing symlink: {node}")
    require(node.resolve().is_relative_to(root), "outside worktree")
    return node


def text(path):
    require(path.is_file() and not path.is_symlink(), f"expected regular file: {path}")
    return path.read_text(encoding="utf-8")


def working_notes(root):
    folder = safe(root, notes.NOTES)
    if not folder.exists():
        return {}
    require(folder.is_dir(), "invalid notes root")
    # 项目自己的子目录不进入决策链。没有本工具索引时不接管已有目录。
    files = {}
    has_subdir = False
    for path in folder.iterdir():
        require(not path.is_symlink(), "symlinks forbidden in Agent Notes")
        if path.is_dir():
            has_subdir = True
        elif path.name != ".DS_Store":
            require(notes.note_path(notes.NOTES + "/" + path.name), f"unexpected note: {path.name}")
            files[path.name] = text(path)
    if has_subdir or notes.INDEX in files:
        require(files.get(notes.INDEX, "").startswith(notes.MARKER + "\n"), "unmanaged notes directory")
    return files


def ensure_single_source(root, shared, *, preview=False):
    """允许主树已包含的完整副本。分叉、删除、改写不进入追加流程。"""
    local = working_notes(root)
    staged = stored_notes(root, ":index")
    baseline = stored_notes(root, resolve_commit(root, "HEAD"))
    if not local:
        require(not staged and not baseline, "missing tracked copy of shared notes")
        require(not (root / notes.NOTES).exists(), "second notes tree is empty")
        return {}
    protect_history(baseline, staged)
    protect_history(staged, local)
    require(notes.INDEX in local and len(local) > 1, "invalid linked decision index")
    additions = {}
    for name, body in local.items():
        if name == notes.INDEX:
            continue
        if name in shared:
            require(shared[name] == body, f"conflicting decision: {name}")
        else:
            additions[name] = body
    if additions:
        require(preview, "pending decisions: show and reconcile with the main worktree first")
        # 同主题双头、同父分叉、断链均由同一解析器拒绝。
        notes.resolve({**shared, **additions})
    return additions


def inspect(root, base=None, *, pending=None):
    require(Path(run_git(root, "rev-parse", "--show-toplevel")).resolve() == root, "specify the worktree root")
    require(not run_git(root, "ls-files", "--", *notes.LOCAL_DIRS), "local task state or raw evidence is staged or tracked")
    branch = run_git(root, "branch", "--show-current") or "HEAD"
    try:
        head = resolve_commit(root, "HEAD")
    except RuntimeError:
        require(branch != "HEAD" and not run_git(root, "for-each-ref", "--format=%(refname)", "refs/heads/" + branch),
                "could not verify HEAD")
        head = None
    # 不将任务分支的 HEAD 当作主工作树决策的可信基准。
    from repository_paths import resolve_repository_roots
    owner = Path(resolve_repository_roots(root)["main_root"])
    files = working_notes(owner)
    additions = {}
    if owner != root:
        require(not run_git(owner, "ls-files", "--", *notes.LOCAL_DIRS), "tracked state or raw evidence in main worktree")
        additions = ensure_single_source(root, files, preview=pending is not None)
    owner_head = resolve_commit(owner, "HEAD") if owner != root else head
    reference = resolve_commit(owner, base) if base else owner_head
    committed = stored_notes(owner, owner_head) if owner_head else {}
    if base:
        require(owner_head, "no committed HEAD to compare")
        protect_history(stored_notes(owner, reference), committed)
    staged = stored_notes(owner, ":index")
    protect_history(committed, staged)
    protect_history(staged, files)
    other = [name for name in SOURCES if safe(owner, name).is_dir() or safe(root, name).is_dir()]
    if files:
        other.append(notes.NOTES)
    active = notes.resolve(files)[0]
    info = {"notes_root": str(owner / notes.NOTES), "branch": branch, "head": head, "baseline": reference, "sources": other,
            "active": active, "pending": committed != files}
    if additions:
        require(other in ([], [notes.NOTES]), "existing decision source; do not import")
        pending.update(additions)
        contents = json.dumps([str(root), info, files, additions], sort_keys=True).encode()
        info["reconciliation"] = {"additions": sorted(additions),
                                  "revision": hashlib.sha256(contents).hexdigest()}
    return files, info


@contextmanager
def lock(root):
    folder = safe(root, ".agents")
    folder.mkdir(exist_ok=True)
    mutex = folder / ".devproof-write.lock"
    try:
        mutex.mkdir()
    except FileExistsError:
        raise ValueError("another writer or stale lock; inspect .agents/.devproof-write.lock") from None
    try:
        yield
    finally:
        mutex.rmdir()


def replace(path, body, marker):
    if path.exists():
        require(text(path).startswith(marker + "\n"), f"refusing to replace existing content: {path}")
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf-8") as f:
        tmp = Path(f.name)
        f.write(body)
    try:
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def append_note(root, files, info, args):
    require(info["sources"] in ([], [notes.NOTES]),
            "reuse the existing decision source; no parallel notes created")
    topic = slug(args.topic)
    prev = info["active"].get(topic)
    require(prev == args.supersedes, "expected the current filename in --supersedes; refresh with show")
    stem = f"{date.today().isoformat()}-{topic}"
    name = stem + ".md"
    n = 1
    while name in files:
        n += 1
        name = f"{stem}-{n}.md"
    body = notes.make_note(topic, args.title, prev, [args.decision, args.why, args.alternatives, args.impact])
    append_records(root, files, {name: body})
    return {"created": notes.NOTES + "/" + name, "supersedes": prev, "topic": topic}


def append_records(root, files, additions):
    """只追加未占用的文件。全部写入成功后，原子替换派生索引。"""
    index = notes.render_index({**files, **additions})
    folder = safe(root, notes.NOTES)
    paths = [notes.NOTES + "/" + key for key in (*additions, notes.INDEX)]
    ignored = run_git(root, "check-ignore", "--no-index", "--", *paths, allowed=(0, 1))
    require(not ignored, "ignored decision path; check project policy")
    folder.mkdir(exist_ok=True)
    created = []
    try:
        for name, body in additions.items():
            path = folder / name
            with path.open("x", encoding="utf-8", newline="\n") as handle:
                created.append((path, body))
                handle.write(body)
        replace(folder / notes.INDEX, index, notes.MARKER)
    except (OSError, ValueError):
        for path, body in created:
            if not path.is_symlink() and text(path) == body:
                path.unlink()
        raise


def reconcile(root, info, args):
    pending = info.get("reconciliation")
    require(pending and args.expect == pending["revision"], "decisions changed; preview with show again")
    owner = Path(info["notes_root"]).parents[1]
    with lock(owner), lock(root):
        additions = {}
        files, live = inspect(root, args.base, pending=additions)
        require(live == info, "decisions changed; preview with show again")
        append_records(owner, files, additions)
    return {"notes_root": info["notes_root"], "created": pending["additions"]}


def task_file(root, info, task):
    # 每个工作树有自己的目录，同一工作树切换分支时分开保存。
    branch = info["branch"] if info["branch"] != "HEAD" else info["head"]
    key = hashlib.sha256(branch.encode()).hexdigest()[:16]
    return safe(root, f"{notes.STATE}/tasks/{slug(task)}-{key}.md")


def decision_digest(info, name):
    if name == "-":
        return "-"
    body = text(safe(Path(info["notes_root"]), name))
    return hashlib.sha256(body.encode()).hexdigest()


def worktree_digest(root):
    """只读 Git 可见的变化。暂存内容由索引对象 ID 标识，未暂存和新增文件按内容核对。"""
    listing = run_git(root, "--no-optional-locks", "-c", "core.fsmonitor=false", "status",
                      "--porcelain=v2", "-z", "--no-renames", "--untracked-files=all",
                      "--ignore-submodules=none", "--", ".", f":(exclude){notes.STATE}",
                      f":(exclude){notes.NOTES}", keep_end=True)
    digest = hashlib.sha256()
    for entry in listing.split("\0"):
        if not entry:
            continue
        digest.update(entry.encode("utf-8") + b"\0")
        if entry.startswith("? "):
            name = entry[2:]
        elif entry.startswith("1 "):
            # v2 普通记录的第九列才是完整路径。文件名可含空白和换行。
            fields = entry.split(" ", 8)
            status, sub, name = fields[1], fields[2], fields[8]
            if status[1] in ".D":
                continue
            if sub.startswith("S"):
                return "-"
        else:
            # 未解决的冲突不能提供可靠基准。
            return "-"
        relative = Path(name)
        path = safe(root, relative.parent) / relative.name
        if path.is_symlink():
            digest.update(b"L" + os.fsencode(os.readlink(path)) + b"\0")
        elif path.is_file():
            with path.open("rb") as stream:
                digest.update(b"X" if os.fstat(stream.fileno()).st_mode & 0o111 else b"F")
                digest.update(hashlib.file_digest(stream, "sha256").digest())
        else:
            return "-"
    return digest.hexdigest()


def task_header(body, task):
    require(body.startswith(f"{TASK_MARK}\n# {task}\n\n"), "unexpected task format")
    header = body.splitlines()
    require(len(header) > 10 and re.fullmatch(r"Worktree: (?:[a-f0-9]{64}|-)", header[10]),
            "missing or invalid worktree digest")
    require(header[3].startswith("Branch: ") and header[4].startswith("Commit: ")
            and header[5].startswith("Updated: ") and header[6] in
            ("Status: active", "Status: blocked", "Status: paused", "Status: done"),
            "invalid checkpoint header")
    return header


def discover_tasks(root, info, selected):
    """只看当前工作树。其他分支的记录没有写入令牌，不替换当前任务。"""
    directory = safe(root, notes.STATE + "/tasks")
    suffix = task_file(root, info, "id").name[2:]
    tasks, history, invalid = [], [], []
    if selected:
        slug(selected)
    for path in sorted(directory.glob("*.md")):
        match = re.fullmatch(rf"({notes.SLUG})-[a-f0-9]{{16}}\.md", path.name)
        if not match or path.is_symlink() or not path.is_file():
            continue
        key = match[1]
        if path.name.endswith(suffix):
            tasks.append(key)
            continue
        if selected and key != selected:
            continue
        try:
            body = text(path)
            lines = task_header(body, key)
            branch = lines[3][8:]
            head = lines[4][8:]
            require(head == "unborn" or re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", head),
                    "invalid recorded commit")
            require(branch and task_file(root, {"branch": branch, "head": head}, key) == path,
                    "task branch mismatch")
        except (ValueError, OSError):
            invalid.append(path.name)
            continue
        item = {"task": key, "branch": branch, "commit": head, "status": lines[6][8:],
                "updated": lines[5][9:], "path": path.relative_to(root).as_posix(),
                "read_only": True, "stale": True}
        if selected:
            item.update(snapshot=body, merged=None)
            if head != "unborn" and info["head"]:
                try:
                    # 仅确认已记录提交的祖先关系。缺失、压缩合并和未提交工作须另查。
                    ancestor = run_git(root, "merge-base", head, info["head"], allowed=(0, 1))
                    item["merged"] = ancestor == head
                except RuntimeError:
                    pass
        history.append(item)
    info.update(tasks=tasks, history=history)
    if invalid:
        info["invalid_history"] = invalid
    folder = root / ".agents/handoff"
    if not folder.is_symlink() and folder.is_dir():
        info["handoffs"] = sorted(p.relative_to(root).as_posix() for p in folder.glob("*.md")
                                  if not p.is_symlink() and p.is_file())


def read_task(root, info, task, worktree=None):
    path = task_file(root, info, task)
    if not path.exists():
        return {"task": task, "revision": "new"}
    body = text(path)
    header = task_header(body, task)
    require(header[3] == "Branch: " + info["branch"], "unexpected task branch")
    head = header[4].removeprefix("Commit: ")
    topic = header[7].removeprefix("Topic: ")
    recorded = header[8].removeprefix("Decision: ")
    active = info["active"].get(topic, "-")
    linked = decision_digest(info, active)
    if worktree is None:
        worktree = worktree_digest(root)
    token = json.dumps([body, info["head"], active, linked, worktree], ensure_ascii=False).encode()
    reasons = ["pending_decision"] if "reconciliation" in info else []
    if head != (info["head"] or "unborn"):
        reasons.append("head")
    if recorded != active or header[9] != "Digest: " + linked:
        reasons.append("decision")
    if worktree == "-" or header[10] == "Worktree: -":
        reasons.append("worktree_unknown")
    elif header[10] != "Worktree: " + worktree:
        reasons.append("worktree")
    return {"task": task, "revision": hashlib.sha256(token).hexdigest(), "topic": topic,
            "stale": bool(reasons), "stale_reasons": reasons, "current_decision": active,
            "snapshot": body, "path": path.relative_to(root).as_posix()}


def write_state(root, info, args):
    worktree = worktree_digest(root)
    current = read_task(root, info, args.task, worktree)
    require(args.expect == current["revision"], "state changed; recheck the diff and tests, then show --task again before updating")
    require(args.status != "blocked" or args.blocker.strip() not in ("", "-"), "describe the blocker")
    topic = args.topic or current.get("topic", "-")
    decision = info["active"].get(topic, "-")
    require(topic == "-" or decision != "-", "unknown decision topic")
    folder = safe(root, notes.STATE)
    folder.mkdir(mode=0o700, exist_ok=True)
    ignore = safe(root, notes.STATE + "/.gitignore")
    if not ignore.exists():
        require(not any(folder.iterdir()), "existing local state directory; preserve project files")
        with ignore.open("x", encoding="utf-8") as f:
            f.write("*\n")
    path = task_file(root, info, args.task)
    index = safe(root, notes.STATE + "/current.md")
    if index.exists():
        require(text(index).startswith(TASK_MARK + "\n"), "existing task index belongs to the project")
    tasks = safe(root, notes.STATE + "/tasks")
    tasks.mkdir(mode=0o700, exist_ok=True)
    relative = [p.relative_to(root).as_posix() for p in (path, index)]
    ignored = run_git(root, "check-ignore", "--", *relative).splitlines()
    require(ignored == relative, "local task paths must be ignored")
    stamp = datetime.now(timezone.utc).isoformat()
    header = (f"{TASK_MARK}\n# {args.task}\n\nBranch: {info['branch']}\nCommit: {info['head'] or 'unborn'}\n"
              f"Updated: {stamp}\nStatus: {args.status}\nTopic: {topic}\nDecision: {decision}\n"
              f"Digest: {decision_digest(info, decision)}\nWorktree: {worktree}\n")
    body = header + "".join(f"\n## {label}\n{field(value)}\n" for label, value in (
        ("目标", args.goal), ("已完成", args.done), ("验证与缺口", args.evidence),
        ("阻塞", args.blocker), ("下一步", args.next)))
    filenames = sorted({p.name for p in tasks.glob("*.md") if not p.is_symlink()} | {path.name})
    links = [f"- [{n}](tasks/{n})" for n in filenames if re.fullmatch(r"[a-z0-9-]+\.md", n)]
    summary = f"{TASK_MARK}\n# Agent State\n\n最近更新 [{args.task}](tasks/{path.name})\n\n"
    replace(path, body, TASK_MARK)
    replace(index, summary + "\n".join(links) + "\n", TASK_MARK)
    return read_task(root, info, args.task)


def execute(args):
    root = args.repo.resolve(strict=True)
    pending = {} if args.command in ("show", "reconcile") else None
    files, info = inspect(root, args.base, pending=pending)
    if args.command == "reconcile":
        return reconcile(root, info, args)
    if args.command == "check":
        return info
    if args.command == "show":
        discover_tasks(root, info, args.task)
        if args.task:
            if args.task not in info["tasks"] and (info["history"] or info.get("invalid_history")):
                info["state"] = {"task": args.task, "status": "history_only", "stale": True,
                                 "read_only": True, "stale_reasons": ["branch"]}
            else:
                info["state"] = read_task(root, info, args.task)
        topic = args.topic or info.get("state", {}).get("topic")
        if topic and topic != "-":
            name = info["active"].get(slug(topic))
            info["decision"] = files.get(name)
            if "reconciliation" in info:
                pending_name = notes.resolve({**files, **pending})[0].get(topic)
                if pending_name in pending:
                    info["pending_decision"] = pending[pending_name]
        return info
    if args.command == "note":
        require(root / notes.NOTES == Path(info["notes_root"]),
                f"write decisions only with --repo set to the main worktree: {Path(info['notes_root']).parents[1]}")
    with lock(root):
        current, live = inspect(root, args.base)
        require((current, live) == (files, info), "repository changed; inspect again")
        if args.command == "note":
            return append_note(root, files, info, args)
        return write_state(root, info, args)


def parser():
    cli = argparse.ArgumentParser(description="Project decisions and per-task local checkpoints.")
    cli.add_argument("--repo", type=Path, required=True)
    cli.add_argument("--base", help="trusted prior Git commit for checking committed history")
    commands = cli.add_subparsers(dest="command", required=True)
    commands.add_parser("check")
    show = commands.add_parser("show")
    show.add_argument("--task")
    show.add_argument("--topic")
    adopt = commands.add_parser("reconcile", help="Append reviewed linked decisions to the main worktree")
    adopt.add_argument("--expect", required=True, help="reconciliation.revision returned by show")
    note = commands.add_parser("note")
    for name in ("topic", "title", "decision", "why", "alternatives", "impact"):
        note.add_argument("--" + name, required=True)
    note.add_argument("--supersedes")
    state = commands.add_parser("state")
    for name in ("task", "goal", "done", "evidence", "next", "expect"):
        state.add_argument("--" + name, required=True)
    state.add_argument("--blocker", default="-")
    state.add_argument("--topic")
    state.add_argument("--status", choices=["active", "blocked", "done", "paused"], required=True)
    return cli


if __name__ == "__main__":
    try:
        report = execute(parser().parse_args())
    except (OSError, RuntimeError, ValueError) as error:
        print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False))
        sys.exit(2)
    print(json.dumps({"ok": True, **report}, ensure_ascii=False, indent=2))
