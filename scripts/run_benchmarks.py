#!/usr/bin/env python3
# [INPUT]: 共享校验入口、资料查询用例和隔离测试结果。
# [OUTPUT]: 汇总实际测试退出码、结构校验和逐例结果。
# [POS]: 在临时副本运行测试。只在显式指定时写报告。
# [PROTOCOL]: Update this header on change, then check AGENTS.md
import argparse
import json
from pathlib import Path

from response_contract import validate_benchmark_run_result, validate_measurement_correctness
from validate_devproof import inspect_package, check_cases, run_package_tests


def run_benchmark_suite():
    cases = check_cases()
    errors = inspect_package()
    run, _ = run_package_tests()
    passed = sum(case["passed"] for case in cases)
    report = {
        "skill_name": "devproof",
        "summary": {"overall_passed": run.returncode == 0 and not errors and passed == len(cases),
                    "tests_passed": run.returncode == 0, "validator_passed": not errors,
                    "evals_passed": passed == len(cases)},
        "test_run": {"command": run.args, "returncode": run.returncode, "passed": run.returncode == 0,
                     "stdout": run.stdout, "stderr": run.stderr},
        "validator_run": {"returncode": int(bool(errors)), "passed": not errors,
                          "stdout": "", "stderr": "\n".join(errors)},
        "eval_run": {"cases": cases, "total": len(cases), "passed": passed},
    }
    validate_benchmark_run_result(report)
    validate_measurement_correctness(report)
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--pretty", action="store_true")
    args = parser.parse_args()
    report = run_benchmark_suite()
    if args.output_dir:
        args.output_dir.mkdir(parents=True, exist_ok=True)
        (args.output_dir / "benchmark-results.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2 if args.pretty else None))
    return 0 if report["summary"]["overall_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
