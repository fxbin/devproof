# [INPUT]: 相同条件的基线、候选与正确性样本。
# [OUTPUT]: 检查可比性、证据摘要与回归优先级。
# [POS]: 覆盖显式基线登记与量化比较。
# [PROTOCOL]: Update this header on change, then check AGENTS.md
"""Numeric optimization must preserve correctness and evidence boundaries."""

from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_DIR / "scripts"))
import compare_benchmark_results as comparator
import register_benchmark_baseline as registry
import response_contract


class MeasuredIterationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="measurement-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.raw = self.root / "raw.json"
        self.raw.write_text('{"fixture": "synthetic correctness and measurement evidence"}\n', encoding="utf-8")
        self.template = json.loads((SKILL_DIR / "assets/measured-benchmark-template.json").read_text(encoding="utf-8"))
        self.template["measurement"]["contract"].update(min_improvement=10, min_samples=3)
        self.template["measurement"]["observation"].update(sample_count=5, stable=True, evidence_refs=[str(self.raw)])

    def report(self, value: float = 1000) -> dict:
        payload = copy.deepcopy(self.template)
        payload["measurement"]["observation"]["value"] = value
        return payload

    def compare(self, baseline: dict, candidate: dict) -> dict:
        return comparator.compare_results(baseline, candidate)

    def test_equal_pass_counts_distinguish_numeric_gain_regression_and_noise(self) -> None:
        for value, expected in ((500, "keep"), (2000, "rollback"), (995, "stop"), (1005, "stop"), (1000, "stop"), (990, "keep"), (1010, "rollback")):
            with self.subTest(value=value):
                result = self.compare(self.report(), self.report(value))
                self.assertEqual(expected, result["decision"])
                self.assertFalse(result["measurement_comparison"]["ci_ratchet_eligible"])

    def test_maximize_and_zero_baseline_use_absolute_effect(self) -> None:
        for baseline_value, value, expected in ((0, 10, "keep"), (0, -10, "rollback"), (0, 0, "stop")):
            with self.subTest(value=value):
                baseline, candidate = self.report(baseline_value), self.report(value)
                for payload in (baseline, candidate):
                    payload["measurement"]["contract"]["direction"] = "maximize"
                self.assertEqual(expected, self.compare(baseline, candidate)["decision"])

    def test_correctness_regression_overrides_speed_gain(self) -> None:
        candidate = self.report(500)
        candidate["summary"]["overall_passed"] = False
        candidate["eval_run"]["passed"] = 0
        candidate["eval_run"]["cases"][0].update(passed=False, failures=["lost user input"])
        self.assertEqual("rollback", self.compare(self.report(), candidate)["decision"])

    def test_correctness_gain_cannot_hide_numeric_regression(self) -> None:
        baseline = self.report()
        baseline["summary"]["overall_passed"] = False
        baseline["eval_run"]["passed"] = 0
        baseline["eval_run"]["cases"][0].update(passed=False, failures=["old defect"])
        self.assertEqual("rollback", self.compare(baseline, self.report(2000))["decision"])

    def test_one_sided_measurement_never_falls_back_to_eval_gain(self) -> None:
        for missing_side in ("baseline", "candidate"):
            baseline, candidate = self.report(), self.report(500)
            (baseline if missing_side == "baseline" else candidate).pop("measurement")
            with self.subTest(missing_side=missing_side):
                self.assertEqual("retry", self.compare(baseline, candidate)["decision"])

    def test_contract_and_environment_drift_require_new_baseline(self) -> None:
        for section, key, value in (("contract", "unit", "s"), ("contract", "direction", "maximize"), ("contract", "min_improvement", 1), ("contract", "min_samples", 1), ("context", "environment", "new-device"), ("context", "scenario", "easier-fixture"), ("context", "aggregation", "mean"), ("context", "harness", "v2")):
            with self.subTest(key=key):
                candidate = self.report(500)
                candidate["measurement"][section][key] = value
                self.assertEqual("retry", self.compare(self.report(), candidate)["decision"])

    def test_insufficient_unstable_or_missing_raw_evidence_is_inconclusive(self) -> None:
        for key, value in (("sample_count", 2), ("stable", False), ("evidence_refs", []), ("evidence_refs", [str(self.root / "missing.json")]), ("evidence_refs", [str(self.root)]), ("evidence_refs", ["raw.json"])):
            with self.subTest(key=key, value=value):
                candidate = self.report(500)
                candidate["measurement"]["observation"][key] = value
                self.assertEqual("retry", self.compare(self.report(), candidate)["decision"])

    def test_proxy_requires_resolved_calibration_evidence(self) -> None:
        baseline, candidate = self.report(), self.report(500)
        for payload in (baseline, candidate):
            payload["measurement"]["contract"]["kind"] = "proxy"
        self.assertEqual("retry", self.compare(baseline, candidate)["decision"])
        for payload in (baseline, candidate):
            payload["measurement"]["contract"]["calibration_evidence_refs"] = [str(self.raw)]
        result = self.compare(baseline, candidate)
        self.assertEqual("keep", result["decision"])
        self.assertEqual("local", result["measurement_comparison"]["evidence_scope"])
        self.assertFalse(result["measurement_comparison"]["ci_ratchet_eligible"])

    def test_nonfinite_values_cannot_be_accepted(self) -> None:
        for value in (float("nan"), float("inf"), float("-inf"), 10**1000):
            with self.subTest(value=str(value)[:20]):
                self.assertEqual("retry", self.compare(self.report(), self.report(value))["decision"])

    def test_schema_rejects_boolean_numbers_unknown_version_and_unknown_fields(self) -> None:
        for section, key, value in (("observation", "value", True), ("observation", "sample_count", True), ("contract", "min_improvement", -1), ("contract", "min_samples", 0)):
            candidate = self.report(500)
            candidate["measurement"][section][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.compare(self.report(), candidate)
        for key, value in (("schema_version", "measurement/v2"), ("ci_ratchet_eligible", True)):
            candidate = self.report(500)
            candidate["measurement"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.compare(self.report(), candidate)

    def test_duplicate_incomplete_and_replaced_correctness_cases_cannot_keep(self) -> None:
        candidates = []
        missing = self.report(500)
        missing["eval_run"]["cases"] = []
        candidates.append(missing)
        duplicate = self.report(500)
        duplicate["eval_run"].update(passed=2, total=2)
        duplicate["eval_run"]["cases"] *= 2
        candidates.append(duplicate)
        replaced = self.report(500)
        replaced["eval_run"]["cases"][0]["prompt"] = "easier correctness test"
        candidates.append(replaced)
        false_counts = self.report(500)
        false_counts["eval_run"]["passed"] = 2
        candidates.append(false_counts)
        for candidate in candidates:
            with self.subTest(candidate=candidate["eval_run"]):
                self.assertEqual("retry", self.compare(self.report(), candidate)["decision"])

    def test_deleted_failed_case_is_not_resolved_failure(self) -> None:
        baseline = self.report()
        baseline["summary"]["overall_passed"] = False
        baseline["eval_run"]["total"] = 2
        baseline["eval_run"]["cases"].append({"id": 2, "prompt": "preserve draft", "passed": False, "failures": ["lost draft"]})
        self.assertEqual("retry", self.compare(baseline, self.report(500))["decision"])

    def test_falsified_overall_pass_and_exit_code_cannot_keep(self) -> None:
        for passed, returncode in ((False, 1), (True, 1)):
            candidate = self.report(500)
            candidate["test_run"] = {"passed": passed, "returncode": returncode, "stdout": "", "stderr": ""}
            with self.subTest(passed=passed):
                self.assertEqual("retry", self.compare(self.report(), candidate)["decision"])

    def test_unresolved_manual_checks_cannot_keep(self) -> None:
        baseline, candidate = self.report(), self.report(500)
        for payload in (baseline, candidate):
            payload["eval_run"].update(total=2, automated_total=1)
            payload["eval_run"]["cases"].append({"id": 2, "prompt": "human UX check", "passed": False, "failures": [], "status": "manual", "runner": "manual", "runtime_dependent": True})
        self.assertEqual("retry", self.compare(baseline, candidate)["decision"])

    def test_adding_manual_check_waits_for_review_instead_of_rollback(self) -> None:
        candidate = self.report(500)
        candidate["eval_run"].update(total=2, automated_total=1, manual=1)
        candidate["eval_run"]["cases"].append({"id": 2, "prompt": "human UX check", "passed": False, "failures": [], "status": "manual", "runner": "manual", "runtime_dependent": True})
        self.assertEqual("retry", self.compare(self.report(), candidate)["decision"])

    def test_legacy_manual_runner_cannot_claim_pass(self) -> None:
        for runner in ("manual", " manual "):
            baseline, candidate = self.report(), self.report(500)
            for payload in (baseline, candidate):
                payload["eval_run"]["cases"][0]["runner"] = runner
            with self.subTest(runner=runner):
                self.assertEqual("retry", self.compare(baseline, candidate)["decision"])

    def test_baseline_correctness_gate_cannot_be_deleted_or_replaced(self) -> None:
        baseline = self.report()
        baseline["test_run"] = {"passed": True, "returncode": 0, "stdout": "", "stderr": "", "command": ["python3", "full_suite.py"]}
        baseline["summary"]["tests_passed"] = True
        for mode in ("drop-run", "drop-summary", "replace-command"):
            candidate = copy.deepcopy(baseline)
            candidate["measurement"]["observation"]["value"] = 500
            if mode == "drop-run":
                candidate.pop("test_run")
                candidate["summary"].pop("tests_passed")
            elif mode == "drop-summary":
                candidate["summary"].pop("tests_passed")
            else:
                candidate["test_run"]["command"] = ["python3", "empty_pass.py"]
            with self.subTest(mode=mode):
                self.assertEqual("retry", self.compare(baseline, candidate)["decision"])

    def test_same_correctness_command_can_run_in_another_worktree(self) -> None:
        baseline, candidate = self.report(), self.report(500)
        for root_name, payload in (("baseline", baseline), ("candidate", candidate)):
            root = self.root / root_name
            payload["test_run"] = {"passed": True, "returncode": 0, "stdout": "", "stderr": "", "cwd": str(root), "command": ["python3", str(root / "tests/full_suite.py")]}
        self.assertEqual("keep", self.compare(baseline, candidate)["decision"])

    def test_nonmeasured_reports_keep_existing_decisions(self) -> None:
        baseline, candidate = self.report(), self.report(500)
        for payload in (baseline, candidate):
            payload.pop("measurement")
        self.assertEqual("stop", self.compare(baseline, candidate)["decision"])
        baseline["summary"]["overall_passed"] = False
        baseline["eval_run"]["passed"] = 0
        baseline["eval_run"]["cases"][0].update(passed=False, failures=["old failure"])
        self.assertEqual("keep", self.compare(baseline, candidate)["decision"])

    def test_baseline_label_cannot_escape_workspace(self):
        for name in (".", "..", "../parent"):
            with self.assertRaises(RuntimeError):
                registry.register_baseline(self.root / "out", name, self.root / "unused")
        self.assertFalse((self.root / "out").exists())

    def test_baseline_snapshot_refuses_stale_expected_digest(self) -> None:
        report_path = self.root / "report.json"
        report_path.write_text(json.dumps(self.report()), encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "changed"):
            registry.register_baseline(self.root / "iterations", "bad", report_path, expected_report_digest="stale")

    def test_template_is_schema_valid_but_cannot_claim_improvement(self) -> None:
        template = json.loads((SKILL_DIR / "assets/measured-benchmark-template.json").read_text(encoding="utf-8"))
        response_contract.validate_benchmark_run_result(template)
        self.assertEqual("retry", self.compare(template, template)["decision"])


if __name__ == "__main__":
    unittest.main()
