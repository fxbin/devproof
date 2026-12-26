#!/usr/bin/env python3
"""
[INPUT]: Git 差异、工作树与项目决策。
[OUTPUT]: 按实际 Git 状态检查阶段，失败时只建议只读核对。
[POS]: 按主工作树和当前工作树核验决策链、进度及证据隔离。
[PROTOCOL]: Update this header on change, then check AGENTS.md

Deterministic guardrails for Git workflow stages (G0-G4).

G4 checks the merge diff for local artifacts and decision conflicts.
"""

from __future__ import annotations

import argparse
from datetime import datetime
import json
import re
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
scripts_text = str(SCRIPT_DIR)
if scripts_text not in sys.path:
    sys.path.insert(0, scripts_text)

import repository_paths  # noqa: E402
import agent_notes
import artifact_boundary_guardrail as boundary


COMMIT_PREFIX_PATTERN = re.compile(
    r"^(feat|fix|refactor|docs|chore|perf|test|build|ci|style)(\([^)]+\))?:\s+\S.+$"
)
SENSITIVE_FILE_PATTERNS = (
    re.compile(r"(^|/)\.env(\.|$)"),
    re.compile(r"(^|/).*\.pem$"),
    re.compile(r"(^|/).*\.key$"),
    re.compile(r"(^|/)id_rsa(\.|$)"),
    re.compile(r"(^|/)secrets?(\.|/|$)"),
)


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def run_git(repo: Path, *args: str) -> str:
    cmd = ["git", "-C", str(repo), *args]
    proc = subprocess.run(cmd, env=agent_notes.git_environment(), capture_output=True, text=True, encoding="utf-8")
    if proc.returncode != 0:
        stderr = (proc.stderr or "").strip()
        raise RuntimeError(f"Command failed: {' '.join(cmd)}; stderr={stderr}")
    # Keep leading porcelain status columns intact.  A global ``strip()`` turns
    # the first `` M path`` entry into ``M path`` and falsely reports an
    # unstaged change as staged during G0.
    return (proc.stdout or "").rstrip()


def run_git_optional(repo: Path, *args: str) -> tuple[int, str]:
    cmd = ["git", "-C", str(repo), *args]
    proc = subprocess.run(cmd, env=agent_notes.git_environment(), capture_output=True, text=True, encoding="utf-8")
    output = (proc.stdout or proc.stderr or "").strip()
    return proc.returncode, output


def check_repo(repo: Path) -> None:
    output = run_git(repo, "rev-parse", "--is-inside-work-tree")
    if output.lower() != "true":
        raise RuntimeError(f"Not a git repo: {repo}")


def current_branch(repo: Path) -> str:
    branch = run_git(repo, "rev-parse", "--abbrev-ref", "HEAD")
    if branch == "HEAD":
        raise RuntimeError("Detached HEAD is not allowed for guarded workflow")
    return branch


def list_staged_files(repo: Path) -> list[str]:
    output = run_git(repo, "diff", "--cached", "--name-only", "--diff-filter=ACMRD")
    if output == "":
        return []
    return [line.strip() for line in output.splitlines() if line.strip()]


def get_head_sha(repo: Path) -> str:
    return run_git(repo, "rev-parse", "HEAD")


def get_stash_count(repo: Path) -> int:
    output = run_git(repo, "stash", "list")
    if output == "":
        return 0
    return len([line for line in output.splitlines() if line.strip()])


def get_repo_checkpoint(repo: Path) -> dict[str, object]:
    branch = current_branch(repo)
    head = get_head_sha(repo)
    porcelain = run_git(repo, "status", "--porcelain")
    staged = 0
    unstaged = 0
    untracked = 0
    for line in porcelain.splitlines():
        if line.startswith("??"):
            untracked += 1
            continue
        if len(line) >= 2:
            x = line[0]
            y = line[1]
            if x != " ":
                staged += 1
            if y != " ":
                unstaged += 1
    return {
        "branch": branch,
        "head": head,
        "staged_changes": staged,
        "unstaged_changes": unstaged,
        "untracked_files": untracked,
        "stash_count": get_stash_count(repo),
    }


def detect_repo_strategy(repo: Path) -> dict[str, str]:
    branches_output = run_git(repo, "for-each-ref", "--format=%(refname:short)", "refs/heads")
    branches = {line.strip() for line in branches_output.splitlines() if line.strip()}
    has_main = "main" in branches
    has_master = "master" in branches
    has_develop = "develop" in branches

    if has_develop and (has_main or has_master):
        base_branch = "main" if has_main else "master"
        return {"strategy": "git-flow-lite", "base_branch": base_branch}
    if has_main:
        return {"strategy": "trunk-main", "base_branch": "main"}
    if has_master:
        return {"strategy": "trunk-master", "base_branch": "master"}
    fallback = "develop" if has_develop else "main"
    return {"strategy": "custom", "base_branch": fallback}


def list_unmerged_files(repo: Path) -> list[str]:
    output = run_git(repo, "diff", "--name-only", "--diff-filter=U")
    if output == "":
        return []
    return [line.strip() for line in output.splitlines() if line.strip()]


def upstream_relation(repo: Path) -> tuple[int, int]:
    code, _ = run_git_optional(repo, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}")
    if code != 0:
        raise RuntimeError("No upstream configured for current branch")
    counts = run_git(repo, "rev-list", "--left-right", "--count", "@{upstream}...HEAD")
    parts = counts.split()
    if len(parts) != 2:
        raise RuntimeError(f"Unexpected rev-list output: {counts}")
    behind = int(parts[0])
    ahead = int(parts[1])
    return behind, ahead


def contains_sensitive_files(files: list[str]) -> list[str]:
    blocked: list[str] = []
    for name in files:
        normalized = name.replace("\\", "/").lower()
        for pattern in SENSITIVE_FILE_PATTERNS:
            if pattern.search(normalized):
                blocked.append(name)
                break
    return blocked


def ensure(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def validate_artifact_boundary(
    repo: Path,
    promotion_file: Path | None = None,
) -> dict[str, object]:
    strategy = detect_repo_strategy(repo)
    base_ref = str(strategy["base_branch"])
    promotions = boundary.load_promotions(promotion_file)
    target = boundary.resolve_commit(repo, base_ref)
    head = boundary.resolve_commit(repo, "HEAD")
    merge_base, changes = boundary.collect_changes(repo, target, head)
    try:
        boundary.check_branch_notes(repo, merge_base, head, changes, target)
    except ValueError as exc:
        raise RuntimeError(f"Agent Notes check failed: {exc}") from exc
    result = boundary.evaluate_gate(repo=repo, changes=changes, promotions=promotions)
    gate = result["artifact_boundary_gate"]
    gate["base_ref"] = base_ref
    gate["head_ref"] = "HEAD"
    gate["merge_base"] = merge_base
    blocking_paths = [str(path) for path in gate.get("blocking_paths", [])]
    ensure(
        bool(result.get("passed")),
        "Artifact boundary gate hold; process-only artifacts remain in merge diff: "
        + (", ".join(blocking_paths) if blocking_paths else "unknown classification error"),
    )
    return gate


def validate_g0(repo: Path) -> dict[str, object]:
    checkpoint = get_repo_checkpoint(repo)
    branch = str(checkpoint["branch"])
    unmerged = list_unmerged_files(repo)
    ensure(len(unmerged) == 0, f"Unmerged files found: {', '.join(unmerged)}")
    staged_changes = int(checkpoint["staged_changes"])
    ensure(
        staged_changes == 0,
        "G0 requires no pre-existing staged changes; unstage current files before entering the workflow",
    )
    return {
        "branch": branch,
        "staged_changes": staged_changes,
        "unstaged_changes": int(checkpoint["unstaged_changes"]),
        "untracked_files": int(checkpoint["untracked_files"]),
        "stash_count": int(checkpoint["stash_count"]),
    }


def validate_agent_notes_if_present(repo: Path) -> dict[str, object]:
    roots = repository_paths.resolve_repository_roots(repo)
    main_root = Path(str(roots["main_root"]))
    execution_root = Path(str(roots["execution_root"]))
    has_notes = any(
        (root / ".agents" / "notes").exists() or (root / ".agents" / "notes").is_symlink()
        for root in (main_root, execution_root)
    )
    if not has_notes:
        has_notes = any(run_git(root, "ls-files", "--", agent_notes.NOTES, *agent_notes.LOCAL_DIRS)
                        or (run_git_optional(root, "rev-parse", "--verify", "--quiet", "HEAD")[0] == 0
                            and run_git(root, "ls-tree", "-r", "--name-only", "HEAD", "--", agent_notes.NOTES))
                        for root in {main_root, execution_root})
    if not has_notes:
        return {"checked": False, "ok": True}
    import verify_agent_notes

    report = verify_agent_notes.verify_agent_notes(repo_root=repo)
    problems = [str(item) for item in report.get("problems", [])]
    ensure(
        bool(report.get("ok")),
        "Agent Notes check failed: " + "; ".join(problems),
    )
    return {
        "checked": True,
        "ok": True,
        "note_count": report.get("note_count", 0),
        "warnings": report.get("warnings", []),
    }


def validate_g1(repo: Path, max_staged_files: int) -> dict[str, object]:
    staged = list_staged_files(repo)
    ensure(len(staged) > 0, "No staged files found")
    ensure(len(staged) <= max_staged_files, f"Too many staged files: {len(staged)} > {max_staged_files}")
    blocked = contains_sensitive_files(staged)
    ensure(len(blocked) == 0, f"Sensitive files detected in staged set: {', '.join(blocked)}")
    ensure(not any(agent_notes.local_state(name) for name in staged), "Local task state and raw evidence must not be git-staged")
    notes_check = validate_agent_notes_if_present(repo)
    return {"staged_files": staged, "staged_count": len(staged), "agent_notes": notes_check}


def validate_g2(repo: Path, commit_message: str | None, max_staged_files: int) -> dict[str, object]:
    staged_result = validate_g1(repo, max_staged_files)
    ensure(commit_message is not None and commit_message.strip() != "", "Commit message is required for G2")
    normalized_message = commit_message.strip()
    ensure(
        COMMIT_PREFIX_PATTERN.match(normalized_message) is not None,
        "Commit message must use semantic prefix, for example: fix: correct xxx",
    )
    return {"commit_message": normalized_message, **staged_result}


def validate_g3(repo: Path) -> dict[str, object]:
    unmerged = list_unmerged_files(repo)
    ensure(len(unmerged) == 0, f"Unmerged files found: {', '.join(unmerged)}")
    behind, ahead = upstream_relation(repo)
    return {
        "behind": behind,
        "ahead": ahead,
        "requires_sync": behind > 0,
    }


def validate_g4(
    repo: Path,
    artifact_promotion_file: Path | None = None,
) -> dict[str, object]:
    g3_result = validate_g3(repo)
    behind = int(g3_result["behind"])
    ahead = int(g3_result["ahead"])
    ensure(behind == 0, f"Branch is behind upstream by {behind} commits")
    ensure(ahead > 0, "No commits ahead of upstream, nothing to push or open PR for")
    artifact_boundary_gate = validate_artifact_boundary(
        repo=repo,
        promotion_file=artifact_promotion_file,
    )
    agent_notes = validate_agent_notes_if_present(repo)
    return {**g3_result, "artifact_boundary_gate": artifact_boundary_gate, "agent_notes": agent_notes}


def validate_stage(
    repo: Path,
    stage: str,
    commit_message: str | None,
    max_staged_files: int,
    artifact_promotion_file: Path | None = None,
) -> dict[str, object]:
    check_repo(repo)
    current_branch(repo)

    validators = {
        "G0": lambda: validate_g0(repo),
        "G1": lambda: validate_g1(repo, max_staged_files),
        "G2": lambda: validate_g2(repo, commit_message, max_staged_files),
        "G3": lambda: validate_g3(repo),
        "G4": lambda: validate_g4(repo, artifact_promotion_file=artifact_promotion_file),
    }
    if stage not in validators:
        raise RuntimeError(f"Unknown stage: {stage}")

    details = validators[stage]()
    return {
        "stage": stage,
        "passed": True,
        "details": details,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate deterministic Git workflow guardrail stages")
    parser.add_argument("--repo", default=".", help="Repository path")
    parser.add_argument("--stage", choices=["G0", "G1", "G2", "G3", "G4"], help="Workflow stage")
    parser.add_argument("--commit-message", default=None, help="Commit message for G2 validation")
    parser.add_argument(
        "--artifact-promotion-file",
        default=None,
        help="Optional JSON promotion manifest used by the mandatory G4 artifact-boundary preflight",
    )
    parser.add_argument(
        "--detect-repo-strategy",
        action="store_true",
        help="Detect repository strategy and recommended base branch",
    )
    parser.add_argument(
        "--max-staged-files",
        type=int,
        default=20,
        help="Maximum allowed staged files for single commit intent",
    )
    parser.add_argument("--pretty", action="store_true", help="Pretty print JSON output")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    repo = Path(args.repo).resolve()
    if args.stage is None and not args.detect_repo_strategy:
        raise SystemExit("Specify --stage or --detect-repo-strategy")

    checkpoint: dict[str, object] | None = None
    stage_result: dict[str, object] | None = None

    try:
        check_repo(repo)
        checkpoint = get_repo_checkpoint(repo)

        strategy_info = detect_repo_strategy(repo) if args.detect_repo_strategy else None
        if args.stage is not None:
            artifact_promotion_file = (
                Path(args.artifact_promotion_file).resolve()
                if args.artifact_promotion_file
                else None
            )
            stage_result = validate_stage(
                repo=repo,
                stage=args.stage,
                commit_message=args.commit_message,
                max_staged_files=max(args.max_staged_files, 1),
                artifact_promotion_file=artifact_promotion_file,
            )

        result = {
            "timestamp": now_iso(),
            "repo": str(repo),
            "checkpoint": checkpoint,
            "stage_result": stage_result,
            "repo_strategy": strategy_info,
            "passed": True if stage_result is None else bool(stage_result.get("passed", False)),
        }
        exit_code = 0
    except Exception as exc:
        result = {
            "timestamp": now_iso(),
            "repo": str(repo),
            "checkpoint": checkpoint,
            "stage_result": {
                "stage": args.stage,
                "passed": False,
            },
            "error": str(exc),
            "recovery_plan": ["git status --short --branch", "git diff --cached --stat"],
            "passed": False,
        }
        exit_code = 2

    if args.pretty:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(exit_code)


if __name__ == "__main__":
    main()
