#!/usr/bin/env python3
"""
[INPUT]: 指定工作树的 Git 变化、决策、任务进度和读取时的版本。
[OUTPUT]: 只读预览待对齐记录。按修订号追加决定或更新本地进度。
[POS]: 决策读取主工作树，进度仅写任务工作树。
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
    files = {}
    for path in folder.rglob("*"):
        require(not path.is_symlink(), "symlinks forbidden in Agent Notes")
        if not path.is_dir():
            if path.name == ".DS_Store":
                continue
            key = path.relative_to(folder).as_posix()
            require(notes.note_path(notes.NOTES + "/" + key), f"unexpected note: {key}")
            files[key] = text(path)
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
    if any("/" in name for name in local):
        require(local == staged == baseline, "second notes tree in execution worktree")
        protect_history(local, shared)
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
    require(not run_git(root, "ls-files", "--", notes.STATE), "local task state is staged or tracked")
    branch = run_git(root, "branch", "--show-current") or "HEAD"
    try:
        head = resolve_commit(root, "HEAD")
    except RuntimeError:
        require(branch != "HEAD" and not run_git(root, "for-each-ref", "--format=%(refname)", "refs/heads/" + branch),
                "could not verify HEAD")
        head = None
    # 不将任务分支的 HEAD 当作主工作树决策的可信基准。
    from repository_paths import resolve_repository_roots
    owner = Path(resolve_repository_roots(root)["state_root"])
    files = working_notes(owner)
    additions = {}
    if owner != root:
        require(not run_git(owner, "ls-files", "--", notes.STATE), "tracked state in main worktree")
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
    legacy = any("/" in name for name in files) or any(
        (owner / notes.NOTES / name).is_dir() for name in ("implemented", "rejected", "proposed", "archived")
    )
    if legacy:
        require(not any(re.fullmatch(notes.NAME, name) for name in files), "mixed decision formats")
    if files:
        other.append(notes.NOTES)
    active = {} if legacy else notes.resolve(files)[0]
    info = {"notes_root": str(owner / notes.NOTES), "branch": branch, "head": head, "baseline": reference, "sources": other,
            "legacy": legacy, "active": active, "pending": committed != files}
    if additions:
        require(not legacy and other in ([], [notes.NOTES]), "existing decision source; do not import")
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
    require(not info["legacy"] and info["sources"] in ([], [notes.NOTES]),
            "reuse the existing decision source or legacy format; no parallel notes created")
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


def read_task(root, info, task, worktree=None):
    path = task_file(root, info, task)
    if not path.exists():
        return {"task": task, "revision": "new"}
    body = text(path)
    require(body.startswith(f"{TASK_MARK}\n# {task}\n\n"), "unexpected task format")
    header = body.splitlines()
    require(len(header) >= 10 and header[3] == "Branch: " + info["branch"], "unexpected task branch")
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
    if worktree == "-" or len(header) <= 10 or not re.fullmatch(r"Worktree: [a-f0-9]{64}", header[10]):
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
        directory = safe(root, notes.STATE + "/tasks")
        suffix = task_file(root, info, "id").name[2:]
        info["tasks"] = sorted(p.name.removesuffix(suffix) for p in directory.glob("*" + suffix)
                               if p.is_file() and not p.is_symlink())
        if args.task:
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
