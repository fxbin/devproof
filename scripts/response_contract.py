#!/usr/bin/env python3
# [INPUT]: 结构化报告与已声明的 JSON Schema。
# [OUTPUT]: 完成证据保留 Schema 异常类型，测量校验返回字段错误。
# [POS]: 量化比较和完成核验共用。
# [PROTOCOL]: Update this header on change, then check AGENTS.md
"""Shared response contract helpers for devproof."""

from __future__ import annotations

import json
import hashlib
from functools import lru_cache
from pathlib import Path


def _get_draft202012_validator():
    try:
        from jsonschema import Draft202012Validator
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "JSON Schema validation requires 'jsonschema'. "
            "Install dependencies via: python -m pip install -r requirements.txt"
        ) from exc
    return Draft202012Validator


SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
BENCHMARK_RUN_RESULT_SCHEMA_JSON_PATH = SKILL_DIR / "references" / "benchmark-run-result.schema.json"
COMPLETION_EVIDENCE_SCHEMA_JSON_PATH = SKILL_DIR / "references" / "completion-evidence.schema.json"


@lru_cache(maxsize=None)
def load_json_schema(schema_path: str) -> dict[str, object]:
    resolved_path = Path(schema_path)
    with resolved_path.open("r", encoding="utf-8") as file:
        payload = json.load(file)
    if not isinstance(payload, dict):
        raise ValueError(f"{resolved_path} must contain a JSON object")
    validator_cls = _get_draft202012_validator()
    validator_cls.check_schema(payload)
    return payload


def validate_payload_against_schema(
    payload: dict[str, object],
    *,
    schema_path: Path,
    label: str,
) -> None:
    validator_cls = _get_draft202012_validator()
    validator = validator_cls(load_json_schema(str(schema_path)))
    errors = sorted(validator.iter_errors(payload), key=lambda item: list(item.path))
    if not errors:
        return
    first = errors[0]
    path = ".".join(str(part) for part in first.path) or "<root>"
    raise ValueError(f"{label} schema validation failed at {path}: {first.message}")


def validate_completion_evidence(payload: dict[str, object]) -> None:
    validator = _get_draft202012_validator()
    validator(load_json_schema(str(COMPLETION_EVIDENCE_SCHEMA_JSON_PATH))).validate(payload)


def validate_benchmark_run_result(payload: dict[str, object]) -> None:
    validate_payload_against_schema(
        payload,
        schema_path=BENCHMARK_RUN_RESULT_SCHEMA_JSON_PATH,
        label="benchmark run result",
    )


def benchmark_report_digest(payload: dict[str, object]) -> str:
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False, allow_nan=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def benchmark_case_status(case: dict[str, object]) -> str:
    if str(case.get("runner", "")).strip() == "manual" or case.get("runtime_dependent"):
        return "manual"
    return str(case.get("status", "passed" if case["passed"] else "failed"))


def validate_measurement_correctness(payload: dict[str, object]) -> None:
    """Require complete correctness evidence for numeric optimization only."""
    runs = payload["eval_run"]
    summary = payload["summary"]
    total = runs["total"]
    passed = runs["passed"]
    automated = runs.get("automated_total", total)
    manual = runs.get("manual", total - automated)
    cases = runs.get("cases", [])
    if not (0 <= passed <= automated <= total) or automated + manual != total:
        raise ValueError("measurement correctness counts are inconsistent")
    if total == 0 or len(cases) != total or len({case["id"] for case in cases}) != total:
        raise ValueError("measurement requires complete, nonempty, unique correctness cases")
    statuses = [benchmark_case_status(case) for case in cases]
    if statuses.count("passed") != passed or statuses.count("manual") != manual:
        raise ValueError("measurement correctness counts do not match case statuses")
    if any(case["passed"] and case["failures"] for case in cases):
        raise ValueError("measurement correctness case claims pass with recorded failures")
    if any(benchmark_case_status(case) == "manual" and (case["passed"] or case.get("status") not in (None, "manual")) for case in cases):
        raise ValueError("measurement manual check cannot claim automated pass")
    checks = [passed == automated]
    for key in ("test_run", "validator_run"):
        if key in payload:
            run = payload[key]
            if run["passed"] != (run["returncode"] == 0):
                raise ValueError(f"measurement {key} contradicts its exit code")
            checks.append(run["passed"])
            summary_key = "tests_passed" if key == "test_run" else "validator_passed"
            if summary_key in summary and summary[summary_key] != run["passed"]:
                raise ValueError(f"measurement summary contradicts {key}")
    for key in ("tests_passed", "validator_passed"):
        if key in summary:
            checks.append(summary[key])
    for key in ("evals_passed", "automated_evals_passed"):
        if key in summary and summary[key] != (passed == automated):
            raise ValueError(f"measurement summary {key} contradicts eval cases")
    if "manual_eval_count" in summary and summary["manual_eval_count"] != manual:
        raise ValueError("measurement summary manual count contradicts eval cases")
    if summary["overall_passed"] != all(checks):
        raise ValueError("measurement overall_passed contradicts correctness evidence")
    for category in runs.get("category_breakdown", []):
        count = category["total"]
        category_automated = category.get("automated_total", count)
        category_manual = category.get("manual", count - category_automated)
        if not (0 <= category["passed"] <= category_automated <= count) or category_manual + category_automated != count:
            raise ValueError("measurement category counts are inconsistent")
