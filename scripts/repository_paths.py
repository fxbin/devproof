# [INPUT]: 目标项目的 Git 工作树列表。
# [OUTPUT]: 返回 main_root 与 execution_root，区分决策和进度。
# [POS]: 为决策与任务区分共享位置和本地位置。
# [PROTOCOL]: Update this header on change, then check AGENTS.md
from __future__ import annotations

import os
from pathlib import Path
import subprocess

import agent_notes


def resolve_repository_roots(repo_path: Path) -> dict[str, object]:
    """Resolve the main worktree (decision owner) and current checkout (execution-root)."""
    execution_root = repo_path.resolve()
    main_root = execution_root
    resolution = "fallback-execution-root"
    try:
        proc = subprocess.run(
            ["git", "-C", str(execution_root), "worktree", "list", "--porcelain", "-z"],
            capture_output=True, env=agent_notes.git_environment(),
            check=False,
        )
        if proc.returncode == 0:
            for record in (proc.stdout or b"").split(b"\0"):
                if record.startswith(b"worktree "):
                    candidate = Path(os.fsdecode(record.removeprefix(b"worktree "))).resolve()
                    if candidate.exists():
                        main_root = candidate
                        resolution = "git-worktree-list"
                    break
    except (OSError, ValueError):
        pass
    return {
        "main_root": str(main_root),
        "execution_root": str(execution_root),
        "separated": main_root != execution_root,
        "resolution": resolution,
    }
