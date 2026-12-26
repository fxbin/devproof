#!/usr/bin/env python3
# [INPUT]: 基线与候选报告及验收阈值。
# [OUTPUT]: 计算差异并给出保留或回滚依据。
# [POS]: 报告比较依据，不自动变更基线。
# [PROTOCOL]: Update this header on change, then check AGENTS.md
"""Compare baseline and candidate benchmark reports for bounded iteration decisions."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import response_contract


def report_digest(payload: dict[str, object]) -> str:
    """Bind local promotion to the report that was actually compared."""
    return response_contract.benchmark_report_digest(payload)


def evidence_files_exist(refs: list[str]) -> bool:
    return bool(refs) and all(Path(ref).is_absolute() and Path(ref).is_file() for ref in refs)


def finite_number(value: object) -> bool:
    try:
        return not isinstance(value, bool) and math.isfinite(value)
    except (TypeError, OverflowError):
        return False


def correctness_command(run: dict[str, object]) -> list[str] | None:
    """Compare check identity while allowing the same suite in another worktree."""
    command = run.get("command")
    if command is None:
        return None
    root = Path(str(run["cwd"])).resolve() if run.get("cwd") else None
    normalized = []
    for token in command:
        path = Path(token)
        if root is not None and path.is_absolute() and path.resolve().is_relative_to(root):
            token = "<repo>/" + str(path.resolve().relative_to(root))
        normalized.append(token)
    return normalized


def compare_measurement(baseline: dict[str, object], candidate: dict[str, object]) -> dict[str, object]:
    """Compare one frozen objective; local evidence never grants CI authority."""
    result = {"status": "inconclusive", "evidence_scope": "local", "ci_ratchet_eligible": False}
    previous = baseline.get("measurement")
    current = candidate.get("measurement")
    if not isinstance(previous, dict) or not isinstance(current, dict):
        return {**result, "reason": "both reports must contain measurement evidence"}
    if previous["contract"] != current["contract"] or previous["context"] != current["context"]:
        return {**result, "reason": "measurement contract or context changed; establish a new baseline"}
    contract = current["contract"]
    threshold = contract["min_improvement"]
    observations = [previous["observation"], current["observation"]]
    values = [item["value"] for item in observations]
    if not all(finite_number(value) for value in [threshold, *values]):
        return {**result, "reason": "measurement values and threshold must be finite numbers"}
    if any(not item["stable"] or item["sample_count"] < contract["min_samples"] for item in observations):
        return {**result, "reason": "measurement is unstable or has insufficient samples"}
    if any(not evidence_files_exist(item["evidence_refs"]) for item in observations):
        return {**result, "reason": "measurement evidence must resolve to absolute local files"}
    if contract["kind"] == "proxy" and not evidence_files_exist(contract.get("calibration_evidence_refs", [])):
        return {**result, "reason": "proxy metric requires resolved user-outcome calibration evidence"}

    for key in ("test_run", "validator_run"):
        if key in baseline and key not in candidate:
            return {**result, "reason": f"baseline correctness evidence {key} was removed"}
        if key in baseline and correctness_command(baseline[key]) is not None and correctness_command(baseline[key]) != correctness_command(candidate[key]):
            return {**result, "reason": f"baseline correctness command {key} was replaced"}
    for key in ("tests_passed", "validator_passed", "evals_passed", "automated_evals_passed"):
        if key in baseline["summary"] and key not in candidate["summary"]:
            return {**result, "reason": f"baseline correctness summary {key} was removed"}

    response_contract.validate_measurement_correctness(baseline)
    response_contract.validate_measurement_correctness(candidate)
    old_cases = {item["id"]: item for item in baseline["eval_run"]["cases"]}
    new_cases = {item["id"]: item for item in candidate["eval_run"]["cases"]}
    identity = lambda item: (item["prompt"], item.get("runner"), item.get("tags", []), response_contract.benchmark_case_status(item) == "manual")
    if any(key not in new_cases or identity(item) != identity(new_cases[key]) for key, item in old_cases.items()):
        return {**result, "reason": "baseline correctness cases were removed or replaced"}
    old_categories = set(category_map(baseline))
    if not old_categories.issubset(category_map(candidate)):
        return {**result, "reason": "baseline correctness categories were removed"}
    if any(response_contract.benchmark_case_status(case) == "manual" for payload in (baseline, candidate) for case in payload["eval_run"]["cases"]):
        return {**result, "reason": "unresolved manual correctness checks require independent review"}

    improvement = values[0] - values[1] if contract["direction"] == "minimize" else values[1] - values[0]
    if not math.isfinite(improvement):
        return {**result, "reason": "measurement delta is not finite"}
    status = "unchanged"
    if improvement > 0 and improvement >= threshold:
        status = "improved"
    elif improvement < 0 and -improvement >= threshold:
        status = "regressed"
    return {
        **result, "status": status, "metric_id": contract["metric_id"], "unit": contract["unit"],
        "baseline_value": values[0], "candidate_value": values[1], "improvement": improvement,
        "min_improvement": threshold, "reason": f"measurement objective {status}",
    }


def load_json(path: Path) -> dict[str, object]:
    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)
    if not isinstance(data, dict):
        raise RuntimeError(f"{path} must contain a JSON object")
    response_contract.validate_benchmark_run_result(data)
    return data


def case_failures(payload: dict[str, object], *, ignore_manual: bool = False) -> dict[str, dict[str, object]]:
    eval_run = payload.get("eval_run", {})
    if not isinstance(eval_run, dict):
        return {}
    cases = eval_run.get("cases", [])
    if not isinstance(cases, list):
        return {}

    failures: dict[str, dict[str, object]] = {}
    for item in cases:
        if not isinstance(item, dict):
            continue
        if ignore_manual and response_contract.benchmark_case_status(item) == "manual":
            continue
        if bool(item.get("passed", False)):
            continue
        case_id = str(item.get("id"))
        failures[case_id] = {
            "id": item.get("id"),
            "prompt": item.get("prompt"),
            "failures": item.get("failures", []),
        }
    return failures


def category_map(payload: dict[str, object]) -> dict[str, dict[str, object]]:
    eval_run = payload.get("eval_run", {})
    if not isinstance(eval_run, dict):
        return {}
    items = eval_run.get("category_breakdown", [])
    if not isinstance(items, list):
        return {}
    return {
        str(item.get("category")): item
        for item in items
        if isinstance(item, dict) and item.get("category") is not None
    }


def summarize(payload: dict[str, object]) -> dict[str, object]:
    summary = payload.get("summary", {})
    eval_run = payload.get("eval_run", {})
    if not isinstance(summary, dict):
        summary = {}
    if not isinstance(eval_run, dict):
        eval_run = {}
    return {
        "overall_passed": bool(summary.get("overall_passed", False)),
        "evals_passed": int(eval_run.get("passed", 0)),
        "evals_total": int(eval_run.get("total", 0)),
    }


def compare_results(baseline: dict[str, object], candidate: dict[str, object]) -> dict[str, object]:
    # The cycle calls this API directly, so validation must not live only in CLI loading.
    response_contract.validate_benchmark_run_result(baseline)
    response_contract.validate_benchmark_run_result(candidate)
    baseline_summary = summarize(baseline)
    candidate_summary = summarize(candidate)

    measured = "measurement" in baseline or "measurement" in candidate
    baseline_failures = case_failures(baseline, ignore_manual=measured)
    candidate_failures = case_failures(candidate, ignore_manual=measured)
    baseline_categories = category_map(baseline)
    candidate_categories = category_map(candidate)

    new_failures = [
        candidate_failures[key]
        for key in sorted(candidate_failures)
        if key not in baseline_failures
    ]
    resolved_failures = [
        baseline_failures[key]
        for key in sorted(baseline_failures)
        if key not in candidate_failures
    ]

    category_regressions: list[dict[str, object]] = []
    category_improvements: list[dict[str, object]] = []
    for category in sorted(set(baseline_categories) | set(candidate_categories)):
        previous = baseline_categories.get(category, {"passed": 0, "total": 0})
        current = candidate_categories.get(category, {"passed": 0, "total": 0})
        previous_passed = int(previous.get("passed", 0))
        previous_total = int(previous.get("total", 0))
        current_passed = int(current.get("passed", 0))
        current_total = int(current.get("total", 0))
        if current_passed < previous_passed:
            category_regressions.append(
                {
                    "category": category,
                    "baseline": {"passed": previous_passed, "total": previous_total},
                    "candidate": {"passed": current_passed, "total": current_total},
                }
            )
        elif current_passed > previous_passed:
            category_improvements.append(
                {
                    "category": category,
                    "baseline": {"passed": previous_passed, "total": previous_total},
                    "candidate": {"passed": current_passed, "total": current_total},
                }
            )

    rollback_reasons: list[str] = []
    if baseline_summary["overall_passed"] and not candidate_summary["overall_passed"]:
        rollback_reasons.append("candidate benchmark no longer passes overall checks")
    if candidate_summary["evals_passed"] < baseline_summary["evals_passed"]:
        rollback_reasons.append("candidate passes fewer evals than baseline")
    if len(new_failures) > 0:
        rollback_reasons.append("candidate introduces new eval failures")
    if len(category_regressions) > 0:
        rollback_reasons.append("candidate regresses one or more benchmark categories")

    keep_reasons: list[str] = []
    if candidate_summary["overall_passed"] and not baseline_summary["overall_passed"]:
        keep_reasons.append("candidate restores overall benchmark pass state")
    if candidate_summary["evals_passed"] > baseline_summary["evals_passed"]:
        keep_reasons.append("candidate passes more evals than baseline")
    if len(resolved_failures) > 0 and len(new_failures) == 0:
        keep_reasons.append("candidate resolves failures without introducing new ones")
    if len(category_improvements) > 0 and len(category_regressions) == 0:
        keep_reasons.append("candidate improves benchmark categories without regressions")

    measurement = None
    if measured:
        try:
            measurement = compare_measurement(baseline, candidate)
        except ValueError as exc:
            measurement = {"status": "inconclusive", "reason": str(exc), "evidence_scope": "local", "ci_ratchet_eligible": False}
        if not candidate_summary["overall_passed"]:
            rollback_reasons.append("measured candidate does not pass correctness checks")
        if measurement["status"] == "regressed":
            rollback_reasons.append(str(measurement["reason"]))

    if rollback_reasons:
        decision = "rollback"
        decision_reason = rollback_reasons
    elif measurement is not None:
        decision = {"improved": "keep", "unchanged": "stop"}.get(str(measurement["status"]), "retry")
        decision_reason = [str(measurement["reason"])]
    elif keep_reasons:
        decision = "keep"
        decision_reason = keep_reasons
    elif candidate_summary == baseline_summary and len(new_failures) == 0 and len(resolved_failures) == 0:
        decision = "stop"
        decision_reason = ["candidate is materially unchanged from baseline"]
    else:
        decision = "retry"
        decision_reason = ["candidate is inconclusive and needs another evidence-backed round"]

    result = {
        "decision": decision,
        "decision_reason": decision_reason,
        "baseline": baseline_summary,
        "candidate": candidate_summary,
        "new_failures": new_failures,
        "resolved_failures": resolved_failures,
        "category_regressions": category_regressions,
        "category_improvements": category_improvements,
    }
    if measurement is not None:
        result["measurement_comparison"] = measurement
        if decision == "keep":
            result["baseline_report_digest"] = report_digest(baseline)
            result["candidate_report_digest"] = report_digest(candidate)
    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Compare two benchmark JSON reports.")
    parser.add_argument("--baseline", required=True, help="Baseline benchmark-results.json")
    parser.add_argument("--candidate", required=True, help="Candidate benchmark-results.json")
    parser.add_argument("--pretty", action="store_true", help="Pretty-print JSON output")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    result = compare_results(
        baseline=load_json(Path(args.baseline).resolve()),
        candidate=load_json(Path(args.candidate).resolve()),
    )
    if args.pretty:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
