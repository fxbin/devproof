#!/usr/bin/env python3
"""
[INPUT]: Git 分支差异、决策笔记和可选的长期文件清单。
[OUTPUT]: 列出临时文件并拦截已接受决策的改写、删除和冲突。
[POS]: 按需审查合并范围，不修改 Git 暂存区。
[PROTOCOL]: Update this header on change, then check AGENTS.md
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path, PurePosixPath
from typing import Iterable

import agent_notes as notes


DURABLE_CODE_SUFFIXES = {
    ".c", ".cc", ".cpp", ".cs", ".go", ".h", ".hpp", ".java", ".js",
    ".jsx", ".kt", ".kts", ".m", ".mm", ".php", ".py", ".rb", ".rs",
    ".scala", ".sh", ".sql", ".swift", ".ts", ".tsx",
}
DURABLE_INFRA_SUFFIXES = {".tf", ".tfvars"}
DURABLE_ROOT_FILES = {
    "agents.md",
    "changelog.md",
    "codeowners",
    "contributing.md",
    "dockerfile",
    "go.mod",
    "go.sum",
    "license",
    "license.md",
    "makefile",
    "package.json",
    "package-lock.json",
    "pnpm-lock.yaml",
    "pyproject.toml",
    "readme.md",
    "requirements.txt",
    "uv.lock",
    "vercel.json",
    "yarn.lock",
}
DURABLE_PATH_SEGMENTS = {
    ".github",
    "app",
    "apps",
    "config",
    "configs",
    "deploy",
    "deployment",
    "infra",
    "lib",
    "migrations",
    "packages",
    "schema",
    "schemas",
    "src",
    "test",
    "tests",
}
PROCESS_ONLY_PATH_PREFIXES = (
    "docs/progress/",
    "docs/status/",
    "docs/handoffs/",
    "tmp/",
    ".tmp/",
)
PROCESS_ONLY_NAME_PATTERNS = (
    re.compile(r"(^|[-_.])prd($|[-_.])", re.IGNORECASE),
    re.compile(r"(^|[-_.])backlog($|[-_.])", re.IGNORECASE),
    re.compile(r"(^|[-_.])roadmap($|[-_.])", re.IGNORECASE),
    re.compile(r"bug[-_.]?matrix", re.IGNORECASE),
    re.compile(r"delivery[-_.]?cycle[-_.]?report", re.IGNORECASE),
    re.compile(r"delivery[-_.]?report", re.IGNORECASE),
    re.compile(r"evidence[-_.]?summary", re.IGNORECASE),
    re.compile(r"architecture[-_.]?review", re.IGNORECASE),
    re.compile(r"meeting[-_.]?notes?", re.IGNORECASE),
    re.compile(r"worker[-_.]?(output|report|notes?)", re.IGNORECASE),
    re.compile(r"verifier[-_.]?(output|report|notes?)", re.IGNORECASE),
    re.compile(r"(^|[-_.])(progress|status|handoff)([-_.]|$)", re.IGNORECASE),
    re.compile(r"(^|[-_.])(draft|snapshot|working-copy)([-_.]|$)", re.IGNORECASE),
)
SKILL_DURABLE_DIRS = {"assets", "evals", "references", "scripts"}


def run_git(repo: Path, *args: str, keep_end=False, allowed=(0,)) -> str:
    cmd = ["git", "-C", str(repo), *args]
    # 按 --repo 确认仓库，避免继承调用者的索引和工作区。
    env = notes.git_environment()
    proc = subprocess.run(cmd, capture_output=True, shell=False, env=env)
    if proc.returncode not in allowed:
        stderr = proc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"Command failed: {' '.join(cmd)}; stderr={stderr}")
    output = proc.stdout.decode("utf-8")
    return output if keep_end else output.rstrip("\n")


def normalize_path(path: str) -> str:
    return str(PurePosixPath(path.replace("\\", "/"))) if path else ""


def is_skill_durable_path(repo: Path, path: str) -> bool:
    """Return true when a path lives in a durable package area under a SKILL.md root."""
    normalized = PurePosixPath(normalize_path(path))
    parts = normalized.parts
    if not parts:
        return False

    for index in range(len(parts)):
        candidate_root = repo.joinpath(*parts[:index]) if index > 0 else repo
        if not (candidate_root / "SKILL.md").is_file():
            continue
        relative_parts = parts[index:]
        if not relative_parts:
            return False
        if relative_parts[0] == "SKILL.md":
            return True
        if relative_parts[0] in SKILL_DURABLE_DIRS:
            return True
    return False


def classify_path(repo: Path, path: str) -> tuple[str, str]:
    normalized = normalize_path(path)
    lower = normalized.lower()
    pure = PurePosixPath(normalized)
    basename = pure.name.lower()
    parts_lower = {part.lower() for part in pure.parts}
    suffix = pure.suffix.lower()

    # 本地状态在技能包目录中也不能当成源码。
    if notes.local_state(normalized):
        return "process-only", "local workflow state"
    if lower.startswith(notes.NOTES + "/"):
        if notes.note_path(normalized):
            return "durable-repository-truth", "project decision record"
        return "process-only", "unrecognized Agent Notes path"
    if is_skill_durable_path(repo, normalized):
        return "durable-repository-truth", "path is owned by a SKILL.md package durable area"

    if any(lower.startswith(prefix) for prefix in PROCESS_ONLY_PATH_PREFIXES):
        return "process-only", "path is reserved for workflow/process state"

    if any(pattern.search(basename) for pattern in PROCESS_ONLY_NAME_PATTERNS):
        return "process-only", "filename matches a transient planning/status artifact pattern"

    if basename in DURABLE_ROOT_FILES or basename.startswith("readme."):
        return "durable-repository-truth", "recognized durable repository root contract"

    if suffix in DURABLE_CODE_SUFFIXES:
        return "durable-repository-truth", "recognized runtime/source/test code suffix"

    if suffix in DURABLE_INFRA_SUFFIXES:
        return "durable-repository-truth", "recognized infrastructure-as-code suffix"

    if ".github" in parts_lower and "workflows" in parts_lower:
        return "durable-repository-truth", "GitHub workflow configuration is durable engineering truth"

    if parts_lower.intersection(DURABLE_PATH_SEGMENTS):
        if suffix not in {".md", ".txt"}:
            return "durable-repository-truth", "path is inside a durable engineering directory"

    if "adr" in parts_lower or "adrs" in parts_lower:
        return "durable-repository-truth", "architecture decision records are durable engineering truth"

    if basename.startswith("openapi.") or basename.startswith("swagger."):
        return "durable-repository-truth", "API schema is durable engineering truth"

    if suffix in {".md", ".mdx", ".txt", ".rst"}:
        return "process-only", "ambiguous documentation fails closed until explicitly promoted"

    return "process-only", "unrecognized artifact type fails closed until explicitly promoted"


def load_promotions(path: Path | None) -> dict[str, dict[str, str]]:
    if path is None:
        return {}
    if not path.is_file():
        raise RuntimeError(f"Promotion file not found: {path}")

    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise RuntimeError("Promotion file must contain a JSON object")
    records = data.get("promotions", [])
    if not isinstance(records, list):
        raise RuntimeError("Promotion file key 'promotions' must be a list")

    result: dict[str, dict[str, str]] = {}
    required = ("path", "work_order_ref", "rationale", "owner", "verifier")
    for index, raw in enumerate(records):
        if not isinstance(raw, dict):
            raise RuntimeError(f"Promotion record #{index + 1} must be an object")
        missing = [key for key in required if not str(raw.get(key, "")).strip()]
        if missing:
            raise RuntimeError(
                f"Promotion record #{index + 1} missing required fields: {', '.join(missing)}"
            )
        normalized = normalize_path(str(raw["path"]))
        if normalized in result:
            raise RuntimeError(f"Duplicate promotion path: {normalized}")
        result[normalized] = {key: str(raw[key]).strip() for key in required}
    return result


def resolve_commit(repo: Path, ref: str) -> str:
    return run_git(repo, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}")


def detect_base_ref(repo: Path, head_ref: str) -> str:
    head = resolve_commit(repo, head_ref)
    for candidate in ("main", "master", "origin/main", "origin/master"):
        try:
            if resolve_commit(repo, candidate) != head:
                return candidate
        except RuntimeError:
            continue
    raise RuntimeError("Unable to detect a distinct base. Pass --base-ref explicitly.")


def collect_changes(repo: Path, base_ref: str, head_ref: str) -> tuple[str, list[dict[str, str]]]:
    head = resolve_commit(repo, head_ref)
    merge_base = run_git(repo, "merge-base", resolve_commit(repo, base_ref), head)
    # NUL 分隔保留中文、空格和制表符。只读两个已确认的提交。
    output = run_git(repo, "diff", "--no-ext-diff", "--name-status", "-z",
                     "--find-renames", merge_base, head, "--")
    fields = iter(output.removesuffix("\0").split("\0") if output else [])
    changes = []
    for status in fields:
        change = {"status": status}
        if status.startswith(("R", "C")):
            change["previous_path"] = next(fields)
        change["path"] = next(fields)
        changes.append(change)
    return merge_base, changes


def evaluate_gate(
    repo: Path,
    changes: Iterable[dict[str, str]],
    promotions: dict[str, dict[str, str]] | None = None,
) -> dict[str, object]:
    promotions = promotions or {}
    changed_artifacts: list[dict[str, object]] = []
    promotion_records: list[dict[str, str]] = []
    blocking_paths: list[str] = []

    seen_paths: set[str] = set()
    for change in changes:
        path = normalize_path(str(change.get("path", "")))
        if not path:
            raise RuntimeError("Changed artifact is missing path")
        if path in seen_paths:
            raise RuntimeError(f"Duplicate changed artifact path: {path}")
        seen_paths.add(path)

        status = str(change.get("status", "M"))
        deleted = status.startswith("D")
        artifact_class, rationale = classify_path(repo, path)
        promotion = promotions.get(path)
        if promotion is not None and not deleted and not notes.local_state(path):
            artifact_class = "promoted"
            rationale = f"explicit promotion: {promotion['rationale']}"
            promotion_records.append(promotion)

        remaining_process_artifact = artifact_class == "process-only" and not deleted
        if remaining_process_artifact:
            blocking_paths.append(path)

        item: dict[str, object] = {
            "path": path,
            "status": status,
            "class": artifact_class,
            "rationale": rationale,
            "merge_impact": "removal" if deleted else "present-in-merge-diff",
        }
        previous_path = change.get("previous_path")
        if previous_path:
            item["previous_path"] = normalize_path(str(previous_path))
        changed_artifacts.append(item)

    unused_promotions = sorted(set(promotions).difference(seen_paths))
    if unused_promotions:
        raise RuntimeError(
            "Promotion file contains paths not present in the merge diff: "
            + ", ".join(unused_promotions)
        )

    verdict = "hold" if blocking_paths else "pass"
    return {
        "artifact_boundary_gate": {
            "changed_artifacts": changed_artifacts,
            "process_only_remaining_in_merge_diff": bool(blocking_paths),
            "blocking_paths": blocking_paths,
            "promotion_records": promotion_records,
            "verdict": verdict,
        },
        "passed": verdict == "pass",
    }


# --- 从 Git 对象读取，避免把本地未提交内容当成分支证据 ---
def stored_notes(repo, revision):
    if revision == ":index":
        listing = run_git(repo, "ls-files", "--stage", "-z", "--", notes.NOTES)
    else:
        listing = run_git(repo, "ls-tree", "-r", "-z", revision, "--", notes.NOTES)
    files = {}
    for entry in listing.split("\0"):
        if not entry:
            continue
        meta, path = entry.split("\t", 1)
        mode, kind, oid = meta.split()
        if revision == ":index":
            oid, stage = kind, oid
            notes.require(stage == "0", f"unmerged note: {path}")
        notes.require(mode in ("100644", "100755"), f"invalid note type: {path}")
        name = path.removeprefix(notes.NOTES + "/")
        files[name] = run_git(repo, "cat-file", "blob", oid, keep_end=True).replace("\r\n", "\n")
    return files


def protect_history(original, candidate):
    for name, body in original.items():
        if name in (notes.INDEX, "archived/manifest.json") or name.startswith("proposed/"):
            continue
        if name.startswith(("implemented/", "rejected/")) and name not in candidate:
            archived = candidate.get("archived/" + name.split("/", 1)[1], "")
            if re.sub(r"(?m)^Archived: [0-9]{4}-[0-9]{2}-[0-9]{2}\n", "", archived) == body:
                continue
        notes.require(candidate.get(name) == body, f"changed or deleted decision: {name}")
    notes.validate(candidate)


def check_branch_notes(repo, base, head, changes, target):
    if not any(c.get(k, "").lower().startswith(notes.NOTES + "/")
               for c in changes for k in ("path", "previous_path")):
        return
    original = stored_notes(repo, base)
    proposed = stored_notes(repo, head)
    protect_history(original, proposed)
    if target != base:
        current = stored_notes(repo, target)
        protect_history(original, current)
        # 仅比较相对共同祖先变更的文件。允许单边归档、提案修改和删除。
        combined = current.copy()
        for key in original.keys() | proposed.keys():
            previous, left, right = original.get(key), current.get(key), proposed.get(key)
            if key == notes.INDEX or right == previous:
                continue
            notes.require(left in (previous, right), f"conflicting branch decisions: {key}")
            if right is None:
                combined.pop(key, None)
            else:
                combined[key] = right
        if not any("/" in key for key in combined):
            notes.resolve(combined)
        else:
            notes.validate(combined)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Classify branch artifacts before PR Ready / default-branch merge"
    )
    parser.add_argument("--repo", default=".", help="Repository path")
    parser.add_argument("--base-ref", default=None, help="Base branch/ref; auto-detects main/master")
    parser.add_argument("--head-ref", default="HEAD", help="Head ref to evaluate")
    parser.add_argument(
        "--promotion-file",
        default=None,
        help="Optional JSON file with explicit promotion records",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Optional path to write the JSON gate evidence",
    )
    parser.add_argument("--pretty", action="store_true", help="Pretty print JSON output")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    repo = Path(args.repo).resolve()
    try:
        if run_git(repo, "rev-parse", "--is-inside-work-tree").lower() != "true":
            raise RuntimeError(f"Not a git repository: {repo}")

        head_ref = str(args.head_ref)
        base_ref = str(args.base_ref) if args.base_ref else detect_base_ref(repo, head_ref)
        promotion_file = Path(args.promotion_file).resolve() if args.promotion_file else None
        promotions = load_promotions(promotion_file)
        head = resolve_commit(repo, head_ref)
        target = resolve_commit(repo, base_ref)
        merge_base, changes = collect_changes(repo, target, head)
        check_branch_notes(repo, merge_base, head, changes, target)
        result = evaluate_gate(repo=repo, changes=changes, promotions=promotions)
        gate = result["artifact_boundary_gate"]
        gate["base_ref"] = base_ref
        gate["head_ref"] = head_ref
        gate["merge_base"] = merge_base
        exit_code = 0 if result["passed"] else 2
    except Exception as exc:
        result = {
            "artifact_boundary_gate": {
                "verdict": "hold",
                "process_only_remaining_in_merge_diff": True,
                "blocking_paths": [],
            },
            "passed": False,
            "error": str(exc),
        }
        exit_code = 2

    output = json.dumps(result, ensure_ascii=False, indent=2 if args.pretty else None)
    if args.output:
        output_path = Path(args.output)
        if not output_path.is_absolute():
            output_path = repo / output_path
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(output + "\n", encoding="utf-8")
    print(output)
    raise SystemExit(exit_code)


if __name__ == "__main__":
    main()
