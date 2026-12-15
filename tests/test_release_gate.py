"""
[INPUT]: 用临时目录构造完成证据及本地文件。
[OUTPUT]: 覆盖无效证据、残留风险、自审及 CI 身份错配。
[POS]: 与主仓工作流测试共享完成证据校验器。
[PROTOCOL]: Update this header on change, then check AGENTS.md
"""

import json
from pathlib import Path
import sys
import tempfile
import unittest

from jsonschema import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from verify_completion_evidence import evaluate_completion_evidence


class CompletionEvidenceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / ".vidt/evidence/release/record.json"
        self.path.parent.mkdir(parents=True)
        self.payload = {
            "schema_version": "completion-evidence/v1",
            "evidence_action": "Run checkout tests",
            "result": {"status": "passed", "summary": "4 tests passed", "exit_code": 0},
            "covered_scope": ["checkout tests"],
            "uncovered_scope": ["none"],
            "residual_risk": ["none"],
            "confidence_grade": "A",
            "evidence_refs": ["python -m unittest"],
        }

    def allowed(self, **expected):
        self.path.write_text(json.dumps(self.payload), encoding="utf-8")
        return evaluate_completion_evidence(self.path, **expected)["completion_allowed"]

    def test_local_artifact_must_exist_under_correct_root(self):
        self.assertTrue(self.allowed())
        self.payload["evidence_refs"].append("result.txt")
        self.assertFalse(self.allowed())
        (self.root / "result.txt").write_text("OK", encoding="utf-8")
        self.payload["evidence_refs"] = ["result.txt"]
        self.assertTrue(self.allowed())

    def test_incomplete_evidence_blocks_completion(self):
        for patch in [
            {"evidence_action": "<todo>"}, {"covered_scope": [" "]},
            {"uncovered_scope": ["manual test"]}, {"residual_risk": ["drift"]},
            {"evidence_refs": ["looks good"]}, {"confidence_grade": "C"},
            {"same_model_self_review": True}, {"worker_model": "model", "verifier_model": "model"},
            {"result": {"status": "passed", "summary": "Tests", "exit_code": 1}},
            *({"result": {"status": status, "summary": "Tests"}} for status in ("failed", "partial", "not_run")),
        ]:
            with self.subTest(patch=patch):
                original = self.payload
                self.payload = original | patch
                self.assertFalse(self.allowed())
                self.payload = original

    def test_missing_fields_fail_schema(self):
        del self.payload["confidence_grade"]
        with self.assertRaises(ValidationError):
            self.allowed()

    def test_ci_requires_current_version_commit_and_exit_code(self):
        expected = {"ci_version": "v1.2.3", "ci_sha": "b" * 40}
        self.assertFalse(self.allowed(**expected))
        self.payload.update(expected, generated_at="2026-01-01T00:00:00+00:00")
        self.assertTrue(self.allowed(**expected))
        self.assertFalse(self.allowed(ci_version="v1.2.3"))
        self.assertFalse(self.allowed(ci_version="v9.9.9", ci_sha="b" * 40))
        self.assertFalse(self.allowed(ci_version="v1.2.3", ci_sha="c" * 40))
        del self.payload["result"]["exit_code"]
        self.assertFalse(self.allowed(**expected))
