#!/usr/bin/env python3
"""
[INPUT]: 项目主工作树的决策记录及当前工作树状态。
[OUTPUT]: 检查原有分层笔记、扁平替代链及跟踪范围。
[POS]: 只检查已有记录。路径与写入由项目记忆入口决定。
[PROTOCOL]: Update this header on change, then check AGENTS.md
Verify Agent Notes tree layout, lifecycle metadata, and cross-tree links.

Root resolution: pass --repo-root (recommended) or --state-root. With neither,
the command fails without inspecting an implicit target.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import repository_paths  # noqa: E402
import agent_notes as notes
import project_memory

LIFECYCLES = ("proposed", "implemented", "rejected", "archived")
CLASSES = (
    "architecture",
    "bug-fix",
    "feature",
    "process",
    "risk",
    "scope",
    "simplification",
    "verification",
)
NAME_RE = re.compile(r"^(?P<date>\d{4}-\d{2}-\d{2})-(?P<slug>[a-z0-9]+(?:-[a-z0-9]+)*)\.md$")
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
ALLOWED_ROOT_ENTRIES = {"proposed", "implemented", "rejected", "archived", "README.md"}


def default_repo_root() -> Path:
    """Target repository = process cwd, never this skill's install directory."""
    return Path.cwd()


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _check_name(path: Path) -> list[str]:
    if NAME_RE.match(path.name):
        return []
    return [f"invalid file name (need yyyy-mm-dd-slug.md): {path.name}"]


def _iter_all_files(notes_root: Path, problems: list[str]) -> list[Path]:
    """Every regular file under the notes tree; symlinked dirs are fail-closed."""
    files: list[Path] = []
    for path in sorted(notes_root.rglob("*")):
        rel = path.relative_to(notes_root)
        if path.is_symlink():
            problems.append(f"symlink inside notes tree is forbidden: {rel.as_posix()}")
            continue
        if path.is_file():
            files.append(path)
    return files


def _resolve_link(note_path: Path, link: str, state_root: Path) -> Path | None:
    target = link.split("#", 1)[0].strip()
    if not target or target.startswith(("http://", "https://", "mailto:")):
        return None
    if target.startswith("/"):
        return state_root / target.lstrip("/")
    return (note_path.parent / target).resolve()


def _git_lines(repo_root: Path, *args: str) -> list[str]:
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo_root), *args],
            capture_output=True, env=notes.git_environment(),
            check=False,
            text=True,
        )
    except OSError:
        return []
    if proc.returncode != 0:
        return []
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]


def verify_agent_notes(
    repo_root: Path | None = None,
    state_root: Path | None = None,
) -> dict[str, object]:
    if repo_root is None and state_root is None:
        repo_root = default_repo_root()
    if repo_root is not None:
        repo_path = Path(repo_root)
        if not repo_path.exists() or not repo_path.is_dir():
            return {
                "ok": False,
                "decision": "fail",
                "problems": [f"repo_root does not exist or is not a directory: {repo_path}"],
                "warnings": [],
                "notes_root": (repo_path / ".agents" / "notes").as_posix(),
                "state_root": str(repo_path),
                "execution_root": str(repo_path),
                "repo_root": str(repo_path),
                "note_count": 0,
            }
        roots = repository_paths.resolve_repository_roots(repo_path)
    else:
        roots = repository_paths.resolve_repository_roots(Path(state_root))  # type: ignore[arg-type]
    root = Path(state_root) if state_root is not None else Path(str(roots["state_root"]))
    execution_root = Path(str(roots["execution_root"]))
    notes_root = root / ".agents" / "notes"
    problems: list[str] = []
    warnings: list[str] = []

    if (root / ".agents").is_symlink():
        return {"ok": False, "decision": "fail", "note_count": 0, "notes_root": str(notes_root),
                "state_root": str(root), "execution_root": str(execution_root), "warnings": [],
                "problems": ["symlink .agents directory is forbidden"]}
    if notes_root.exists() or notes_root.is_symlink():
        if notes_root.is_symlink():
            problems.append(f"notes root must be a real directory, not a symlink: {notes_root}")
        if not notes_root.is_dir():
            problems.append(f"notes root is not a directory: {notes_root}")

    shadow = execution_root / ".agents" / "notes"
    if execution_root != root and (shadow.exists() or shadow.is_symlink() or (execution_root / ".git").exists()):
        try:
            project_memory.ensure_single_source(execution_root, project_memory.working_notes(root))
        except (OSError, RuntimeError, ValueError) as exc:
            problems.append(f"second notes tree: {exc}")

    for checkout in {root, execution_root}:
        # 历史本地文件只作 Git 防误提交检查，不查目录内容或恢复任务。
        for path in _git_lines(checkout, "ls-files", "--", notes.STATE, notes.LEGACY_LOCAL):
            problems.append(f"local task state must not be git-tracked: {checkout}:{path}")

    flat_count = 0
    flat = False
    if notes_root.is_dir() and not notes_root.is_symlink():
        flat = any(NAME_RE.fullmatch(p.name) for p in notes_root.iterdir())
        if flat:
            try:
                files_by_name = project_memory.working_notes(root)
                notes.validate(files_by_name)
                flat_count = len(files_by_name) - int(notes.INDEX in files_by_name)
            except (OSError, ValueError, RuntimeError) as exc:
                problems.append(str(exc))
        for entry in sorted(notes_root.iterdir()):
            name = entry.name
            if entry.is_symlink() and name not in ALLOWED_ROOT_ENTRIES:
                problems.append(f"symlink entry at notes root is forbidden: {name}")
                continue
            if flat and NAME_RE.fullmatch(name):
                continue
            if name in ALLOWED_ROOT_ENTRIES:
                continue
            problems.append(
                f"unexpected entry at notes root (only {sorted(ALLOWED_ROOT_ENTRIES)}): {name}"
            )

        if (notes_root / "INDEX.md").exists():
            problems.append("INDEX.md is forbidden; the lifecycle/class tree is the inventory")

    files = []
    if notes_root.is_dir() and not notes_root.is_symlink():
        files = _iter_all_files(notes_root, problems)

    for path in files:
        rel = path.relative_to(notes_root)
        parts = rel.parts
        if path.name == "README.md" and len(parts) == 1:
            continue
        if len(parts) == 2 and parts[0] == "archived" and parts[1] == "manifest.json":
            continue
        if flat and len(parts) == 1 and NAME_RE.fullmatch(path.name):
            continue
        if len(parts) != 3:
            problems.append(f"expected lifecycle/class/name.md: {rel.as_posix()}")
            continue
        lifecycle, class_name, name = parts
        if lifecycle not in LIFECYCLES:
            problems.append(f"unknown lifecycle '{lifecycle}': {rel.as_posix()}")
            continue
        if class_name not in CLASSES:
            problems.append(f"unknown class '{class_name}': {rel.as_posix()}")
        if not name.endswith(".md"):
            problems.append(f"unexpected non-markdown file in note tree: {rel.as_posix()}")
            continue
        problems.extend(f"{rel.as_posix()}: {item}" for item in _check_name(path))
        text = path.read_text(encoding="utf-8")
        fields = notes.frontmatter_fields(text)
        status = fields.get("Status", "")
        if "Status" not in fields:
            problems.append(f"{rel.as_posix()}: missing Status line")
        else:
            allowed_prefixes = notes.STATUS_PREFIX.get(lifecycle, ())
            lowered = status.lower()
            if allowed_prefixes and not any(
                lowered.startswith(prefix) for prefix in allowed_prefixes
            ):
                problems.append(
                    f"{rel.as_posix()}: Status {status!r} does not match lifecycle '{lifecycle}'"
                )
            elif lifecycle == "rejected" and "—" not in status and "-" not in status:
                warnings.append(f"{rel.as_posix()}: rejected Status should include a short reason")
        if lifecycle == "archived" and "Archived" not in fields:
            problems.append(f"{rel.as_posix()}: archived note missing Archived date")
        for link in LINK_RE.findall(text):
            target = _resolve_link(path, link, root)
            if target is None:
                continue
            if target.exists():
                continue
            if notes.local_state(link) or notes.local_state(target.as_posix()):
                warnings.append(
                    f"{rel.as_posix()}: local state pointer not present here -> {link}"
                )
            else:
                problems.append(f"{rel.as_posix()}: broken link -> {link}")

    archived_root = notes_root / "archived"
    manifest_path = archived_root / "manifest.json"
    if archived_root.is_dir() and not notes_root.is_symlink():
        if not manifest_path.is_file():
            problems.append("archived/manifest.json missing")
        else:
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                problems.append(f"archived/manifest.json unreadable: {exc}")
                manifest = None
            entries = (manifest or {}).get("entries") or []
            known = {
                e.get("path"): e.get("sha256")
                for e in entries
                if isinstance(e, dict) and e.get("path")
            }
            on_disk = {
                path.relative_to(notes_root).as_posix()
                for path in archived_root.rglob("*.md")
            }
            for rel in sorted(known):
                if rel not in on_disk:
                    problems.append(f"archived note listed in manifest but missing on disk: {rel}")
            for path in sorted(archived_root.rglob("*.md")):
                rel = path.relative_to(notes_root).as_posix()
                digest = _sha256(path)
                if rel not in known:
                    problems.append(f"archived note not in manifest: {rel}")
                elif known[rel] != digest:
                    problems.append(f"archived note digest drifted (frozen): {rel}")

    if not problems and (root / ".git").exists():
        try:
            project_memory.inspect(root)
        except (OSError, ValueError, RuntimeError) as exc:
            problems.append(str(exc))
    return {
        "ok": not problems,
        "decision": "pass" if not problems else "fail",
        "notes_root": notes_root.as_posix(),
        "state_root": str(root),
        "execution_root": str(execution_root),
        "repo_root": str(Path(repo_root).resolve()) if repo_root is not None else str(root),
        "note_count": flat_count + len([p for p in files if p.suffix == ".md" and len(p.relative_to(notes_root).parts) == 3]),
        "problems": problems,
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify Agent Notes tree and links.")
    parser.add_argument(
        "--repo-root",
        default=None,
        help="Explicit path to the target repository.",
    )
    parser.add_argument("--state-root", default=None, help="Explicit state-root override.")
    parser.add_argument("--pretty", action="store_true", help="Pretty-print JSON output.")
    args = parser.parse_args(argv)
    if args.repo_root is None and args.state_root is None:
        # Fail closed on the historical footgun: silently checking skill-hub
        # while the operator believes the target project is under review.
        print(
            json.dumps(
                {
                    "ok": False,
                    "decision": "fail",
                    "problems": [
                        "pass --repo-root <target-project> (or --state-root); "
                        "defaulting to cwd is only valid when you already run inside the target repo"
                    ],
                    "warnings": [],
                },
                ensure_ascii=False,
                indent=2 if args.pretty else None,
            )
        )
        return 1
    result = verify_agent_notes(
        repo_root=Path(args.repo_root) if args.repo_root else None,
        state_root=Path(args.state_root) if args.state_root else None,
    )
    indent = 2 if args.pretty else None
    print(json.dumps(result, ensure_ascii=False, indent=indent, sort_keys=True))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
