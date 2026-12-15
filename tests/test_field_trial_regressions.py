"""
[INPUT]: 历史交付案例与规则函数。
[OUTPUT]: 验证案例完整性、迁移漂移与资源身份。
[POS]: 保护现场回归的关键失败分支。
[PROTOCOL]: Update this header on change, then check AGENTS.md
"""
from __future__ import annotations

import sys
import unittest
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "references" / "field-trial-regression-cases.json"
sys.path.insert(0, str(ROOT / "scripts"))
import check_field_trial_regressions as checker


class FieldTrials(unittest.TestCase):
    def test_field_trial_regression_suite_passes(self):
        report = checker.run(CASES)
        assert report["result"] == "passed"
        assert report["failed"] == 0
        assert report["cases"] >= 8

    def test_field_trial_case_ids_are_unique_and_cover_real_failures(self):
        cases = json.loads(CASES.read_text(encoding="utf-8"))
        ids = [case["id"] for case in cases]
        kinds = {case["kind"] for case in cases}
        assert len(ids) == len(set(ids))
        assert {
            "production_gate",
            "permission_diagnosis",
            "operator_handoff",
            "migration_drift",
            "release_train_issue",
            "semantic_boundary",
            "truth_reconciliation",
            "hotfix",
        } <= kinds

    def test_green_code_with_pending_remote_migration_is_hold(self):
        case = {
            "kind": "production_gate",
            "input": {
                "code_pass": True,
                "remote_required": True,
                "resource_identity_verified": True,
                "control_required": True,
                "control_pass": False,
                "data_required": False,
                "data_pass": False,
                "migration_history_state": "aligned",
            },
        }
        assert checker.evaluate_case(case) == "hold"

    def test_resource_identity_precedes_permission_diagnosis(self):
        assert checker.evaluate_case(
            {
                "kind": "permission_diagnosis",
                "input": {
                    "resource_identity_verified": False,
                    "capability_verified": False,
                },
            }
        ) == "verify_resource_identity"

    def test_visible_localized_text_cannot_drive_semantics(self):
        assert checker.evaluate_case(
            {
                "kind": "semantic_boundary",
                "input": {"semantic_source": "visible_text", "localized": True},
            }
        ) == "spec_violation"
