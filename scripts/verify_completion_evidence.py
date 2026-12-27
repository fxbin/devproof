#!/usr/bin/env python3
# [INPUT]: 本地完成记录，可选的可信版本文件和提交 SHA。
# [OUTPUT]: 分开报告复核状态、完成范围与 CI 身份错配。
# [POS]: 所有相对引用只从证据文件所在目录解析。独立命令与发布核验共用。
# [PROTOCOL]: Update this header on change, then check AGENTS.md
"""Verify completion evidence before done/ready/handoff claims."""

from __future__ import annotations

import argparse
from datetime import datetime
import shlex
import re
import json
from pathlib import Path

import response_contract


COMMAND_PREFIXES = {
    "bun",
    "cargo",
    "deno",
    "git",
    "go",
    "gradle",
    "java",
    "jest",
    "make",
    "mvn",
    "node",
    "npm",
    "npx",
    "pnpm",
    "playwright",
    "pytest",
    "python",
    "python3",
    "rg",
    "ruff",
    "tox",
    "tsc",
    "uv",
    "vitest",
    "yarn",
}
ARTIFACT_SUFFIXES = {
    ".csv",
    ".html",
    ".json",
    ".jsonl",
    ".log",
    ".md",
    ".pdf",
    ".png",
    ".sarif",
    ".txt",
    ".xml",
    ".yaml",
    ".yml",
}


def compact_string_list(values: object) -> list[str]:
    if not isinstance(values, list):
        return []
    return [str(item).strip() for item in values if str(item).strip()]


def load_completion_evidence(evidence_path: Path) -> dict[str, object]:
    with evidence_path.open("r", encoding="utf-8") as file:
        payload = json.load(file)
    response_contract.validate_completion_evidence(payload)
    return payload


def is_effectively_none(values: list[str]) -> bool:
    if len(values) == 0:
        return False
    return all(value.lower() in {"none", "n/a", "not applicable"} for value in values)


def is_placeholder(value: str) -> bool:
    stripped = value.strip()
    return stripped.startswith("<") and stripped.endswith(">")


def placeholder_values(values: list[str]) -> list[str]:
    return [value for value in values if is_placeholder(value)]


def is_command_ref(value: str) -> bool:
    stripped = value.strip()
    if len(stripped.split()) < 2 or len(stripped.splitlines()) != 1 or "://" in stripped:
        return False
    first = stripped.split()[0]
    return first in COMMAND_PREFIXES


def is_path_like_ref(value: str) -> bool:
    stripped = value.strip()
    if stripped == "" or "://" in stripped or "\n" in stripped:
        return False
    candidate = Path(stripped)
    if stripped.startswith((".", "/", "~")) or "/" in stripped:
        return True
    return candidate.suffix.lower() in ARTIFACT_SUFFIXES


def evaluate_evidence_refs(evidence_refs: list[str], repo_root: Path, evidence: Path) -> list[dict[str, object]]:
    checks: list[dict[str, object]] = []
    for raw in evidence_refs:
        value = raw.strip()
        if is_command_ref(value):
            checks.append(
                {
                    "ref": value,
                    "kind": "command",
                    "verifiable": True,
                    "exists": None,
                }
            )
            continue
        if is_path_like_ref(value):
            path = Path(value).expanduser()
            resolved = path if path.is_absolute() else repo_root / path
            is_file = resolved.is_file()
            distinct = is_file and not resolved.samefile(evidence)
            checks.append(
                {
                    "ref": value,
                    "kind": "artifact",
                    "verifiable": distinct,
                    "exists": is_file,
                    "resolved_path": str(resolved),
                }
            )
            continue
        checks.append(
            {
                "ref": value,
                "kind": "note",
                "verifiable": False,
                "exists": None,
            }
        )
    return checks


def add_ci_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--ci-version-file", type=Path, help="Trusted checkout VERSION. Pair with --ci-sha.")
    parser.add_argument("--ci-sha", help="Expected commit from CI, never from the evidence itself.")


def read_ci_version(path: Path | None) -> str | None:
    return path.read_text(encoding="utf-8").strip() if path is not None else None


def ci_errors(data: dict, ci_version: str | None, ci_sha: str | None) -> list[str]:
    errors = []
    result = data["result"]
    if ci_version is not None or ci_sha is not None or "ci_sha" in data:
        if not ci_version or ci_version != data.get("ci_version"):
            errors.append("missing or mismatched CI version")
        if not ci_sha or ci_sha != data.get("ci_sha"):
            errors.append("missing or mismatched CI commit")
        if result.get("exit_code") != 0:
            errors.append("CI requires exit_code 0")
    if "ci_sha" in data:
        try:
            stamped = datetime.fromisoformat(data["generated_at"])
        except ValueError:
            errors.append("invalid CI timestamp")
        else:
            if stamped.tzinfo is None:
                errors.append("CI timestamp must include a time zone")
    return errors


def review_status(payload, evidence, same_model, blockers, ci_sha):
    """只核对声明及其引用。审批人身份和真实复核内容仍由宿主确认。"""
    review = payload.get("review", {})
    status = review.get("status", "unverified")
    if status == "independent" and same_model:
        blockers.append("same-model work cannot be independent")
        return "self_review"
    if status not in ("independent", "waived"):
        return "self_review" if same_model else status
    revision = review.get("revision")
    name = review.get("record", "")
    record = evidence.parent / name
    if (not revision or (ci_sha and ci_sha != revision) or not record.is_file()
            or record.is_symlink() or not record.resolve().is_relative_to(evidence.parent)
            or record.samefile(evidence) or record.stat().st_size > 1024 * 1024):
        blockers.append("missing or mismatched review record")
        return "unverified"
    body = record.read_text(encoding="utf-8")
    # 清单也会带有提交号。只承认单独记录的、与本次声明一致的版本行。
    if not re.search(rf"^Review: {status} {revision}$", body, re.MULTILINE):
        blockers.append("review record does not match this status and revision")
        return "unverified"
    return status


def evaluate_completion_evidence(
    evidence_path: Path, *, ci_version: str | None = None, ci_sha: str | None = None
) -> dict[str, object]:
    resolved_evidence = evidence_path.resolve()
    repo_root = resolved_evidence.parent
    evidence_rel = resolved_evidence.name

    payload = load_completion_evidence(resolved_evidence)
    result = payload.get("result", {})
    if not isinstance(result, dict):
        result = {}
    status = str(result.get("status", "")).strip()
    grade = str(payload.get("confidence_grade", "")).strip()
    covered_scope = compact_string_list(payload.get("covered_scope"))
    uncovered_scope = compact_string_list(payload.get("uncovered_scope"))
    residual_risk = compact_string_list(payload.get("residual_risk"))
    evidence_refs = compact_string_list(payload.get("evidence_refs"))
    evidence_ref_checks = evaluate_evidence_refs(evidence_refs, repo_root, resolved_evidence)

    worker_model = str(payload.get("worker_model", "")).strip()
    verifier_model = str(payload.get("verifier_model", "")).strip()
    same_model_self_review = payload.get("same_model_self_review", False) or (
        bool(worker_model)
        and bool(verifier_model)
        and worker_model == verifier_model
    )

    blockers = ci_errors(payload, ci_version, ci_sha)
    review = review_status(payload, resolved_evidence, same_model_self_review, blockers, ci_sha)
    warnings: list[str] = []
    if status == "passed" and result.get("exit_code") not in (None, 0):
        blockers.append("passed evidence contradicts nonzero exit_code")
    if status == "failed":
        blockers.append("evidence result status is failed")
    elif status in {"partial", "not_run"}:
        warnings.append(f"evidence result status is {status}")
    action = str(payload.get("evidence_action", "")).strip()
    summary = str(result.get("summary", "")).strip()
    fields = [action, summary, *payload["covered_scope"], *payload["evidence_refs"],
              *payload["uncovered_scope"], *payload["residual_risk"]]
    if any(not item.strip() for item in fields):
        blockers.append("blank evidence field")
    if is_placeholder(action):
        warnings.append("evidence_action still contains a template placeholder")
    if is_placeholder(summary):
        warnings.append("result.summary still contains a template placeholder")
    if grade == "C":
        warnings.append("confidence grade C cannot support a completion claim")
    placeholder_scope = placeholder_values(covered_scope + uncovered_scope + residual_risk + evidence_refs)
    if placeholder_scope:
        warnings.append("completion evidence still contains template placeholders")
    if not is_effectively_none(uncovered_scope):
        warnings.append("uncovered_scope contains non-empty residual scope")
    if not is_effectively_none(residual_risk):
        warnings.append("residual_risk contains non-empty risk")
    if not covered_scope or is_effectively_none(covered_scope):
        blockers.append("covered_scope has no actual coverage")
    if len(evidence_refs) == 0:
        blockers.append("evidence_refs is empty")
    missing_artifact_refs = [
        str(item.get("ref", ""))
        for item in evidence_ref_checks
        if item.get("kind") == "artifact" and not bool(item.get("exists"))
    ]
    if any(item["kind"] == "artifact" and item["exists"] and not item["verifiable"]
           for item in evidence_ref_checks):
        blockers.append("evidence must not reference itself or a link to itself")
    if missing_artifact_refs:
        warnings.append("evidence_refs reference missing artifacts")
    if evidence_refs and not any(bool(item.get("verifiable")) for item in evidence_ref_checks):
        warnings.append("evidence_refs contain no verifiable command or existing artifact")
    if same_model_self_review and status == "passed":
        warnings.append(
            f"same model self-review detected (worker={worker_model}, verifier={verifier_model}); "
            "independent verification recommended"
        )

    if blockers:
        decision = "blocked"
        completion_allowed = False
        reason = "; ".join(blockers)
        next_action = "fix failed or structurally incomplete completion evidence before claiming completion"
    elif warnings:
        decision = "continue"
        completion_allowed = False
        reason = "; ".join(warnings)
        next_action = "close uncovered scope or residual risk, then re-run completion evidence verification"
    else:
        decision = "complete"
        completion_allowed = True
        reason = "record checks passed. Current revision, scope and freshness are not established by this check"
        next_action = "verify the current revision, scope and freshness before using the evidence"

    # 这里只检查已有记录，不建议用模板覆盖失败证据。
    commands = [f"python scripts/verify_completion_evidence.py --evidence {shlex.quote(str(resolved_evidence))} --pretty"]
    if ci_version is not None or ci_sha is not None or "ci_sha" in payload:
        commands = []
    return {
        "ok": completion_allowed,
        "source_gate": "completion-evidence",
        "decision": decision,
        "reason": reason,
        "completion_allowed": completion_allowed,
        "evidence_path": evidence_rel,
        "artifact_base": str(repo_root),
        "status": status,
        "confidence_grade": grade,
        "worker_model": worker_model,
        "verifier_model": verifier_model,
        "same_model_self_review": same_model_self_review,
        "review_status": review,
        "review_identity_verified": False,
        "blockers": blockers,
        "warnings": warnings,
        "covered_scope": covered_scope,
        "uncovered_scope": uncovered_scope,
        "residual_risk": residual_risk,
        "evidence_refs": evidence_refs,
        "evidence_ref_checks": evidence_ref_checks,
        "follow_up": {
            "next_action": next_action,
            "resume_anchor": evidence_rel,
            "recommended_commands": commands,
        },
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Verify completion evidence gate.")
    parser.add_argument(
        "--evidence",
        required=True, type=Path, help="Explicit evidence file. See artifact_base for the sole reference root.",
    )
    add_ci_arguments(parser)
    parser.add_argument("--pretty", action="store_true", help="Pretty-print JSON output.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    try:
        result = evaluate_completion_evidence(
            Path(args.evidence).resolve(), ci_version=read_ci_version(args.ci_version_file), ci_sha=args.ci_sha
        )
        exit_code = 0 if bool(result.get("ok")) else 1
    except Exception as exc:
        result = {"ok": False, "source_gate": "completion-evidence", "decision": "invalid", "error": str(exc)}
        exit_code = 2
    if args.pretty:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(exit_code)


if __name__ == "__main__":
    main()
