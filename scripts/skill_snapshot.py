#!/usr/bin/env python3
"""
[INPUT]: 技能目录及快照目标。
[OUTPUT]: 复制可分发内容，排除私有点目录和测试产物，保留 .github。
[POS]: 仅给本地基准建立新的隔离副本。
[PROTOCOL]: Update this header on change, then check AGENTS.md
Copy filtered devproof snapshots for tests and workflows."""

from __future__ import annotations

import shutil
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent

IGNORED_DIR_NAMES = {
    ".git",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".agents",
}
IGNORED_FILE_SUFFIXES = {".pyc"}
IGNORED_FILE_NAMES = {".DS_Store"}


def _should_ignore(relative_path: Path) -> bool:
    parts = relative_path.parts
    if any(part in IGNORED_DIR_NAMES for part in parts):
        return True
    if any(part.startswith(".") and part != ".github" for part in parts):
        return True
    if parts[:2] in {("evals", "benchmark-results"), ("evals", "benchmark-results.json"),
                      ("evals", "benchmark-report.md")}:
        return True
    if len(parts) >= 2 and parts[0] == "evals" and parts[1].startswith("release-gate"):
        return True
    if relative_path.name in IGNORED_FILE_NAMES:
        return True
    if relative_path.suffix in IGNORED_FILE_SUFFIXES:
        return True
    return False


def build_snapshot_ignore(source_root: Path):
    source_root = source_root.resolve()

    def ignore(directory: str, names: list[str]) -> set[str]:
        current_dir = Path(directory).resolve()
        ignored: set[str] = set()
        for name in names:
            candidate = current_dir / name
            relative_path = candidate.relative_to(source_root)
            if _should_ignore(relative_path):
                ignored.add(name)
        return ignored

    return ignore


def copy_skill_snapshot(target_dir: Path, source_root: Path | None = None) -> Path:
    source = source_root.resolve() if source_root is not None else SKILL_DIR
    shutil.copytree(source, target_dir, ignore=build_snapshot_ignore(source))
    return target_dir
