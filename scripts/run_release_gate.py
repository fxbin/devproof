#!/usr/bin/env python3
# [INPUT]: 显式完成记录、可选 CI 版本和提交、当前技能基准。
# [OUTPUT]: 对当前技能的本地预检给出 ship 或 hold 及证据缺口。
# [POS]: 无发布权限。证据缺失或格式错误时停止，不改变基线。
# [PROTOCOL]: Update this header on change, then check AGENTS.md
import argparse
import json
from pathlib import Path

from jsonschema import ValidationError

from run_benchmarks import run_benchmark_suite
from verify_completion_evidence import add_ci_arguments, evaluate_completion_evidence, read_ci_version


def run_release_gate(completion_evidence, ci_version_file=None, ci_sha=None):
    result = {"decision": "hold", "scope": "DevProof local preflight only"}
    try:
        evidence = evaluate_completion_evidence(
            completion_evidence, ci_version=read_ci_version(ci_version_file), ci_sha=ci_sha)
        result["completion_evidence"] = evidence
        if not evidence["completion_allowed"]:
            return result | {"reason": evidence["reason"]}
        report = run_benchmark_suite()
        result["summary"] = report["summary"]
        if not report["summary"]["overall_passed"]:
            return result | {"reason": "Local benchmark failed", "benchmark": report}
        return result | {"decision": "ship", "reason": "Local checks and supplied record passed"}
    except ValidationError as exc:
        return result | {"reason": exc.message}
    except (OSError, RuntimeError, ValueError) as exc:
        return result | {"reason": str(exc)}


def main():
    parser = argparse.ArgumentParser(description="Local DevProof preflight. Never publishes.")
    parser.add_argument("--completion-evidence", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--pretty", action="store_true")
    add_ci_arguments(parser)
    args = parser.parse_args()
    result = run_release_gate(args.completion_evidence, args.ci_version_file, args.ci_sha)
    output = json.dumps(result, indent=2 if args.pretty else None)
    if args.output_dir:
        args.output_dir.mkdir(parents=True, exist_ok=True)
        (args.output_dir / "release-gate-result.json").write_text(output + "\n", encoding="utf-8")
    print(output)
    return 0 if result["decision"] == "ship" else 2


if __name__ == "__main__":
    raise SystemExit(main())
