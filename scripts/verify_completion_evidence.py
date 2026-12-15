#!/usr/bin/env python3
"""
[INPUT]: 读取 v1 完成证据、JSON Schema 及可选的 CI 版本和提交。
[OUTPUT]: 返回完成判定和阻塞原因。无效输入以非零状态退出。
[POS]: 核验预检记录。此处不执行证据内命令，不授权发布。
[PROTOCOL]: Update this header on change, then check AGENTS.md
"""

import argparse
import json
from datetime import datetime
from pathlib import Path

from jsonschema import Draft202012Validator, ValidationError


SCHEMA = Path(__file__).resolve().parents[1] / "references" / "completion-evidence.schema.json"
COMMANDS = frozenset(
    "bun cargo deno git go gradle java jest make mvn node npm npx pnpm playwright "
    "pytest python python3 rg ruff tox tsc uv vitest yarn".split()
)
EMPTY = {"none", "n/a", "not applicable"}


def check_references(refs: list[str], root: Path) -> list[str]:
    errors = []
    verified = False
    for ref in refs:
        if len(ref.splitlines()) != 1 or "://" in ref:
            continue
        if len(ref.split()) > 1 and ref.split()[0] in COMMANDS:
            verified = True
        elif "/" in ref or Path(ref).suffix:
            if (root / Path(ref).expanduser()).is_file():
                verified = True
            else:
                errors.append(f"missing artifact: {ref}")
    if not verified:
        errors.append("no command or existing artifact in evidence_refs")
    return errors


def evaluate_completion_evidence(
    evidence_path: Path, *, ci_version: str | None = None, ci_sha: str | None = None
) -> dict:
    path = evidence_path.resolve()
    data = json.loads(path.read_text(encoding="utf-8"))
    Draft202012Validator(json.loads(SCHEMA.read_text(encoding="utf-8"))).validate(data)
    root = next((p.parent for p in path.parents if p.name == ".vidt"), path.parent)
    result = data["result"]
    errors = check_references([ref.strip() for ref in data["evidence_refs"]], root)

    if ci_version is not None or ci_sha is not None:
        if not ci_version or ci_version != data.get("ci_version"):
            errors.append("missing or mismatched CI version")
        if not ci_sha or ci_sha != data.get("ci_sha"):
            errors.append("missing or mismatched CI commit")
        if result.get("exit_code") != 0:
            errors.append("CI requires exit_code 0")
    if "ci_sha" in data and datetime.fromisoformat(data["generated_at"]).tzinfo is None:
        errors.append("CI timestamp must include a time zone")
    if result["status"] != "passed" or result.get("exit_code") not in (None, 0):
        errors.append("result must pass without a failing exit code")
    if data["confidence_grade"] == "C":
        errors.append("confidence grade C cannot support completion")
    if data.get("same_model_self_review") or (
        "worker_model" in data and data["worker_model"].strip() == data.get("verifier_model", "").strip()
    ):
        errors.append("same model self-review cannot support independent verification")

    fields = [data["evidence_action"], result["summary"], *data["covered_scope"], *data["evidence_refs"]]
    if any(not s.strip() or (s.strip().startswith("<") and s.strip().endswith(">")) for s in fields):
        errors.append("blank or placeholder evidence")
    if all(s.strip().lower() in EMPTY for s in data["covered_scope"]):
        errors.append("no covered scope")
    for field in ("uncovered_scope", "residual_risk"):
        if any(item.strip().lower() not in EMPTY for item in data[field]):
            errors.append(f"unresolved {field}")

    return {
        "ok": not errors,
        "completion_allowed": not errors,
        "decision": "blocked" if errors else "complete",
        "blockers": errors,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Check evidence records without running referenced commands.")
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--ci-version-file", type=Path)
    parser.add_argument("--ci-sha")
    parser.add_argument("--pretty", action="store_true")
    args = parser.parse_args()
    try:
        version = args.ci_version_file.read_text(encoding="utf-8").strip() if args.ci_version_file else None
        result = evaluate_completion_evidence(args.evidence, ci_version=version, ci_sha=args.ci_sha)
        code = 0 if result["ok"] else 1
    except (OSError, ValueError, RuntimeError, ValidationError) as exc:
        result = {"ok": False, "completion_allowed": False, "decision": "invalid", "error": str(exc)}
        code = 2
    print(json.dumps(result, ensure_ascii=False, indent=2 if args.pretty else None))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
