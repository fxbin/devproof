"""
[INPUT]: 用临时目录构造完成证据及本地文件。
[OUTPUT]: 覆盖证据路径、四种复核声明、无效字段及 CI 身份错配。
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
        self.path = self.root / "evidence.json"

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

    def test_explicit_release_record_uses_only_its_designated_root(self):
        import subprocess
        script = Path(__file__).resolve().parents[1] / "scripts/verify_completion_evidence.py"
        self.payload["evidence_refs"] = ["result.txt"]
        for folder in [".vidt/evidence/release", "reports", "artifacts/evidence/release"]:
            self.path = self.root / folder / "record.json"
            self.path.parent.mkdir(parents=True)
            artifact = self.root / "result.txt"
            neighbor = self.path.parent / "result.txt"
            for at_root, beside in [(True, False), (False, True), (False, False), (True, True)]:
                with self.subTest(folder=folder, at_root=at_root, beside=beside):
                    for exists, path in [(at_root, artifact), (beside, neighbor)]:
                        if exists:
                            path.write_text("OK", encoding="utf-8")
                        else:
                            path.unlink(missing_ok=True)
                    allowed = beside
                    self.assertEqual(self.allowed(), allowed)
                    result = subprocess.run([sys.executable, "-B", script, "--evidence", self.path],
                                            cwd=self.root, capture_output=True)
                    self.assertEqual(result.returncode, 0 if allowed else 1)
                    self.assertEqual(json.loads(result.stdout)["completion_allowed"], allowed)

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

    def test_review_status_requires_scope_and_evidence(self):
        self.assertTrue(self.allowed())
        self.assertEqual(evaluate_completion_evidence(self.path)["review_status"], "unverified")
        self.payload["review"] = {"status": "independent", "revision": "a"*40, "record": "review.md"}
        self.assertFalse(self.allowed())
        (self.root / "review.md").write_text("checked paths", encoding="utf-8")
        self.assertFalse(self.allowed())
        (self.root / "review.md").write_text("Review: independent " + "a"*40 + "\nChecked file isolation", encoding="utf-8")
        self.assertTrue(self.allowed())
        self.assertEqual(evaluate_completion_evidence(self.path)["review_status"], "independent")
        self.payload.update(worker_model="model", verifier_model="model")
        self.assertFalse(self.allowed())
        self.assertEqual(evaluate_completion_evidence(self.path)["review_status"], "self_review")
        del self.payload["worker_model"], self.payload["verifier_model"]
        self.payload["review"]["status"] = "waived"
        self.assertFalse(self.allowed())
        (self.root / "review.md").write_text("Review: waived " + "a"*40 + "\nOwner waived second opinion", encoding="utf-8")
        self.assertTrue(self.allowed())
        self.assertEqual(evaluate_completion_evidence(self.path)["review_status"], "waived")
        self.payload["review"]["record"] = "evidence.json"
        self.assertFalse(self.allowed())

    def test_review_preview_cannot_substitute_for_review_or_waiver(self):
        self.payload["review"] = {"status": "independent", "revision": "a"*40, "record": "scope.json"}
        preview = {"status": "pending_review", "reviewed_files": 0, "preview": {"to": "a"*40}}
        (self.root / "scope.json").write_text(json.dumps(preview), encoding="utf-8")
        for kind in ("independent", "waived"):
            self.payload["review"]["status"] = kind
            self.assertFalse(self.allowed())
            self.assertEqual(evaluate_completion_evidence(self.path)["review_status"], "unverified")

    def test_missing_fields_fail_schema(self):
        del self.payload["confidence_grade"]
        with self.assertRaisesRegex(ValidationError, "confidence_grade"):
            self.allowed()

    def test_invalid_schema_blocks_every_public_gate(self):
        import subprocess
        self.path.write_text("{}", encoding="utf-8")
        for name, flags, code, field in [
            ("verify_completion_evidence", ["--evidence"], 2, "ok"),
            ("verify_action", ["--check", "completion-evidence", "--completion-evidence"], 1, "allowed"),
            ("run_release_gate", ["--completion-evidence"], 2, "decision"),
        ]:
            with self.subTest(command=name):
                script = Path(__file__).resolve().parents[1] / "scripts" / f"{name}.py"
                result = subprocess.run([sys.executable, "-B", script, *flags, self.path], capture_output=True)
                self.assertEqual(result.returncode, code, result.stderr)
                self.assertEqual(json.loads(result.stdout)[field], "hold" if field == "decision" else False)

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

    def test_conflicting_review_and_blank_claims(self):
        for patch in [
            {"same_model_self_review": True, "worker_model": "a", "verifier_model": "b"},
            {"covered_scope": ["none", "N/A"]}, {"evidence_action": " "},
            {"result": {"status": "passed", "summary": "  "}},
            {"evidence_refs": ["python -m unittest", "  "]},
            {"covered_scope": ["checkout", " "]}, {"evidence_refs": ["python"]},
            {"evidence_refs": ["python -m unittest\nnot a command"]},
            {"evidence_refs": ["./evidence"]},
        ]:
            with self.subTest(patch=patch):
                original = self.payload
                self.payload = original | patch
                self.assertFalse(self.allowed())
                self.payload = original

    def test_ci_cannot_downgrade_to_local(self):
        expected = {"ci_version": "v1.2.3", "ci_sha": "c" * 40}
        self.payload.update(expected, generated_at="2026-01-01T00:00:00Z")
        self.assertFalse(self.allowed())
        for stamp in ["2026-01-01T00:00:00", "yesterday"]:
            self.payload.update(generated_at=stamp)
            self.assertFalse(self.allowed(**expected))

    def test_self_reference_and_no_destructive_repair(self):
        self.payload["evidence_refs"] = [str(self.path)]
        self.assertFalse(self.allowed())
        result = evaluate_completion_evidence(self.path)
        self.assertIn("itself", result["reason"])
        self.assertFalse(any(cmd.startswith("cp ") for cmd in result["follow_up"]["recommended_commands"]))
        alias = self.root / "record.json"
        alias.hardlink_to(self.path)
        self.payload["evidence_refs"] = ["python -m unittest", str(alias)]
        self.assertFalse(self.allowed())
