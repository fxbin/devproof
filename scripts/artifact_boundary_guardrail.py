#!/usr/bin/env python3
"""
[INPUT]: Git 两端提交、根层决策链和按提交及文件对象核对的例外。
[OUTPUT]: 区分工程文件和过程资料。拦截过期例外和已采纳决定的改写。
[POS]: 按需审查合并范围，不修改 Git 暂存区。
[PROTOCOL]: Update this header on change, then check AGENTS.md
"""
from __future__ import annotations

import argparse
import json
import posixpath
import re
import subprocess
from pathlib import Path, PurePosixPath
from typing import Iterable

import agent_notes as notes


DURABLE_CODE_SUFFIXES = {
    ".c", ".cc", ".cpp", ".cs", ".go", ".h", ".hpp", ".java", ".js",
    ".mjs", ".cjs", ".jsx", ".kt", ".kts", ".m", ".mm", ".php", ".py", ".rb", ".rs",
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


def tracked_files(repo, revision):
    """读取目标提交中的路径、模式和对象，避免受检出分支及本地改动影响。"""
    entries = run_git(repo, "ls-tree", "-rz", "--full-tree", revision, keep_end=True)
    result = {}
    for entry in entries.split("\0"):
        if entry:
            meta, name = entry.split("\t", 1)
            mode, _, oid = meta.split()
            result[name] = (mode, oid)
    return result


def project_links(repo, tree, changed):
    """只读提交中的入口。识别根指南和包脚本点名的输入，不执行工程代码。"""
    def read(name):
        mode, oid = tree.get(name, ("", ""))
        if mode not in ("100644", "100755"):
            return ""
        try:
            return run_git(repo, "cat-file", "blob", oid)
        except UnicodeDecodeError:
            return ""

    links = set()
    for name in ("README.md", "AGENTS.md"):
        body = read(name)
        for link in re.findall(r"\]\((?:\./)?([^()#?\s]+)(?:#[^)]*)?\)", body):
            if link.startswith(("docs/", "examples/", "templates/")) and link.endswith((".md", ".json")):
                links.add(link)
        for line in body.splitlines():
            if direct := re.match(r"^[-*] `?(docs/[\w./-]+\.md)`?(?:\s|$)", line):
                links.add(direct[1])
            if re.match(r"^[-*] `docs/`[：:]", line):
                links.update("docs/" + s for s in re.findall(r"`([\w.-]+\.md)`", line))

    # 只看受影响 JSON 所属的最近包。动态路径、变量与未登记脚本仍需人工确认。
    packages = set()
    for path in changed:
        if path.endswith(".json") and not path.endswith("package.json"):
            for folder in PurePosixPath(path).parents:
                if (folder / "package.json").as_posix() in tree:
                    packages.add(folder)
                    break
    for folder in packages:
        try:
            package = json.loads(read((folder / "package.json").as_posix()))
        except ValueError:
            continue
        commands = package.get("scripts") if isinstance(package, dict) else None
        if not isinstance(commands, dict):
            continue
        entries = {m for cmd in commands.values() if isinstance(cmd, str)
                   for m in re.findall(r"(?:^|&&\s*)node\s+([\w./-]+\.[cm]?js)(?=\s|$)", cmd)}
        for entry in entries:
            script = folder / entry
            if script.is_absolute() or ".." in script.parts:
                continue
            body = read(script.as_posix())
            for match in re.finditer(r"""readFileSync\(\s*(?:resolve\(\s*)?['"]([\w./-]+\.json)['"]""", body):
                links.add((folder / match[1]).as_posix())
            for match in re.finditer(r"""new URL\(\s*['"]([\w./-]+\.json)['"]\s*,\s*import\.meta\.url\s*\)""", body):
                links.add(posixpath.normpath(str(script.parent / match[1])))
    return links


def is_skill_durable_path(repo: Path, path: str, tree=None) -> bool:
    """Return true when a path lives in a durable package area under a SKILL.md root."""
    normalized = PurePosixPath(normalize_path(path))
    parts = normalized.parts
    if not parts:
        return False

    for index in range(len(parts)):
        marker = "/".join((*parts[:index], "SKILL.md"))
        if tree is None:
            if not (repo / marker).is_file():
                continue
        elif tree.get(marker, ("",))[0] not in ("100644", "100755"):
            continue
        relative_parts = parts[index:]
        if not relative_parts:
            return False
        if relative_parts[0] == "SKILL.md":
            return True
        if relative_parts[0] in SKILL_DURABLE_DIRS:
            return True
    return False


def classify_path(repo: Path, path: str, *, tree=None, links=()) -> tuple[str, str]:
    normalized = normalize_path(path)
    lower = normalized.lower()
    pure = PurePosixPath(normalized)
    basename = pure.name.lower()
    parts_lower = {part.lower() for part in pure.parts}
    suffix = pure.suffix.lower()

    # 本地状态和原始证据在技能包目录中也不能当成源码。
    if notes.local_state(normalized):
        return "process-only", "local workflow state"
    if lower.startswith(notes.NOTES + "/"):
        if notes.note_path(normalized):
            return "durable-repository-truth", "project decision record"
        return "process-only", "unrecognized Agent Notes path"
    if ".agents" in parts_lower and not lower.startswith(".agents/skills/"):
        return "process-only", "private project records"
    if is_skill_durable_path(repo, normalized, tree):
        return "durable-repository-truth", "path is owned by a SKILL.md package durable area"

    if any(lower.startswith(prefix) for prefix in PROCESS_ONLY_PATH_PREFIXES):
        return "process-only", "path is reserved for workflow/process state"

    if any(pattern.search(basename) for pattern in PROCESS_ONLY_NAME_PATTERNS):
        return "process-only", "filename matches a transient planning/status artifact pattern"

    if lower in (".gitignore", ".github/pull_request_template.md", "third_party_notices.md", "upstream.md"):
        return "durable-repository-truth", "repository configuration"
    if normalized in links and not parts_lower.intersection(
            {"internal", "private", "evidence", "tmp", "secrets", "credentials", "logs", "local"}
    ) and not any(part.startswith(".") for part in pure.parts) and not re.search(
            r"(^|[_.-])(keys?|secret|credentials?|private|token|local|debug|dump)([_.-]|$)", basename
    ):
        return "durable-repository-truth", "declared project document or package input"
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
    revision = data.get("revision")
    if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", revision):
        raise RuntimeError("Expected full reviewed revision. Rerun the boundary check and review the file objects.")
    records = data.get("promotions")
    if not isinstance(records, list):
        raise RuntimeError("Promotion file key 'promotions' must be a list")

    result: dict[str, dict[str, str]] = {}
    required = ("path", "blob", "rationale", "verifier")
    for index, raw in enumerate(records):
        if not isinstance(raw, dict):
            raise RuntimeError(f"Promotion record #{index + 1} must be an object")
        missing = [key for key in required if not isinstance(raw.get(key), str) or not raw[key].strip()]
        if missing:
            raise RuntimeError(
                f"Promotion record #{index + 1} missing required fields: {', '.join(missing)}"
            )
        normalized = normalize_path(raw["path"])
        if normalized != raw["path"] or normalized.startswith("/") or ".." in PurePosixPath(normalized).parts:
            raise RuntimeError("Expected an exact repository-relative path")
        if normalized in result:
            raise RuntimeError(f"Duplicate promotion path: {normalized}")
        result[normalized] = {"revision": revision, **{key: raw[key] for key in required}}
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
    *, revision: str | None = None,
) -> dict[str, object]:
    promotions = promotions or {}
    changed_artifacts: list[dict[str, object]] = []
    promotion_records: list[dict[str, str]] = []
    blocking_paths: list[str] = []

    tree = tracked_files(repo, revision) if revision else None
    changes = list(changes)
    links = project_links(repo, tree, (item["path"] for item in changes)) if tree is not None else set()
    reviewed = {}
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
        artifact_class, rationale = classify_path(repo, path, tree=tree, links=links)
        mode, blob = tree.get(path, ("", "")) if tree is not None else ("", "")
        if tree is not None and not deleted and mode not in ("100644", "100755"):
            artifact_class, rationale = "process-only", "review non-regular file separately"
        promotion = promotions.get(path)
        if promotion is not None and not deleted and not notes.local_state(path):
            # 例外仅说明文件用途。禁止跨分支借用、路径改名或模式变更。
            prior = promotion.get("revision")
            if not revision or not prior or mode not in ("100644", "100755"):
                raise RuntimeError(f"Missing reviewed revision or regular file: {path}")
            if prior not in reviewed:
                if resolve_commit(repo, prior) != prior:
                    raise RuntimeError("Expected an immutable commit")
                if prior != revision:
                    run_git(repo, "merge-base", "--is-ancestor", prior, revision)
                reviewed[prior] = tree if prior == revision else tracked_files(repo, prior)
            if reviewed[prior].get(path) != (mode, blob) or promotion.get("blob") != blob:
                raise RuntimeError(f"Changed file or stale promotion: {path}. Review the current blob.")
            artifact_class = "promoted"
            rationale = f"explicit promotion: {promotion['rationale']}"
            promotion_records.append(promotion)

        remaining_process_artifact = artifact_class == "process-only" and not deleted
        if remaining_process_artifact:
            blocking_paths.append(path)

        item: dict[str, object] = {
            "path": path,
            "status": status,
            "blob": blob or None,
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
            "revision": revision,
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
        if "/" in path.removeprefix(notes.NOTES + "/"):
            continue
        mode, kind, oid = meta.split()
        if revision == ":index":
            oid, stage = kind, oid
            notes.require(stage == "0", f"unmerged note: {path}")
        notes.require(mode in ("100644", "100755"), f"invalid note type: {path}")
        name = path.removeprefix(notes.NOTES + "/")
        files[name] = run_git(repo, "cat-file", "blob", oid, keep_end=True).replace("\r\n", "\n")
    # 只对 Git 里真实存在的决策建立基准。独立说明文件不构成决定。
    if files.keys() == {notes.INDEX} and not files[notes.INDEX].startswith(notes.MARKER):
        return {}
    return files


def protect_history(original, candidate):
    for name, body in original.items():
        if name == notes.INDEX:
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
        # 两边各自通过后，合并正文并检查跨分支的替代冲突。
        combined = current.copy()
        for name, body in proposed.items():
            if name == notes.INDEX:
                continue
            notes.require(name not in current or current[name] == body,
                          f"conflicting branch decisions: {name}")
            combined[name] = body
        notes.resolve(combined)


def check_range(repo, base_ref, head_ref, promotion_file=None):
    """命令行与 Git 合并前检查共用冻结的提交范围。"""
    promotions = load_promotions(promotion_file)
    head = resolve_commit(repo, head_ref)
    target = resolve_commit(repo, base_ref)
    merge_base, changes = collect_changes(repo, target, head)
    check_branch_notes(repo, merge_base, head, changes, target)
    result = evaluate_gate(repo, changes, promotions, revision=head)
    result["artifact_boundary_gate"].update(base_ref=base_ref, head_ref=head_ref,
                                            base_revision=target, merge_base=merge_base)
    return result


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
        result = check_range(repo, base_ref, head_ref, promotion_file)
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
