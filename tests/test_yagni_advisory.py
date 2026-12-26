"""
[INPUT]: 差异文件、异常路径和审查结果。
[OUTPUT]: 校验复杂度提示和输入错误的分类。
[POS]: 同一真实路径测试覆盖各平台，模拟异常另测。
[PROTOCOL]: Update this header on change, then check AGENTS.md
"""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock


SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_DIR / "scripts"))
import verify_action


class YagniAdvisoryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def scan(self, content: str):
        path = self.root / "worker.diff"
        path.write_text(content, encoding="utf-8")
        return verify_action._verify_yagni(path)

    def assert_boundary(self, outcome):
        details = outcome["details"]
        self.assertEqual("added-line-patterns-only", details["scan_scope"])
        self.assertIs(False, details["necessity_assessed"])
        self.assertIs(True, details["normal_verification_required"])

    def assert_input_error(self, outcome, exception_name: str):
        self.assertIs(False, outcome["allowed"])
        self.assertEqual("input_error", outcome["details"]["scan_status"])
        self.assertEqual("not_assessed", outcome["details"]["verdict"])
        self.assertEqual([], outcome["details"]["hits"])
        self.assertTrue(
            outcome["details"]["scan_error"].startswith(f"{exception_name}: "),
            outcome["details"]["scan_error"],
        )
        self.assert_boundary(outcome)

    def test_contract_interface_and_auth_middleware_are_advisory(self):
        for line in (
            "+export interface PaymentContract { id: string; }\n",
            "+const authMiddleware = requireIdentity();\n",
        ):
            with self.subTest(line=line):
                outcome = self.scan(line)
                self.assertIs(True, outcome["allowed"])
                self.assertEqual("completed", outcome["details"]["scan_status"])
                self.assertEqual("advisory", outcome["details"]["verdict"])
                self.assertTrue(outcome["details"]["hits"])
                self.assert_boundary(outcome)

    def test_wrapper_remains_a_review_hint_without_an_automatic_rejection(self):
        outcome = self.scan("+class ResultWrapper { constructor(value) { this.value = value; } }\n")
        self.assertIs(True, outcome["allowed"])
        self.assertIn("new wrapper", [hit["label"] for hit in outcome["details"]["hits"]])
        self.assertEqual("advisory", outcome["details"]["verdict"])
        self.assert_boundary(outcome)

    def test_security_keyword_does_not_hide_other_abstraction_hints(self):
        outcome = self.scan("+const authMiddleware = requireIdentity();\n+class ResultWrapper {}\n")
        self.assertIs(True, outcome["allowed"])
        self.assertIn("auth", outcome["details"]["red_line_keywords_found"])
        labels = [hit["label"] for hit in outcome["details"]["hits"]]
        self.assertIn("new middleware", labels)
        self.assertIn("new wrapper", labels)
        self.assert_boundary(outcome)

    def test_no_keyword_hits_cannot_approve_an_unsafe_change(self):
        outcome = self.scan('+return { role: "admin", permitted: true };\n')
        self.assertIs(True, outcome["allowed"])
        self.assertEqual([], outcome["details"]["hits"])
        self.assertEqual([], outcome["details"]["red_line_keywords_found"])
        self.assertNotIn("No YAGNI violations detected", outcome["summary"])
        self.assert_boundary(outcome)

    def test_data_and_accessibility_hints_cannot_exempt_normal_verification(self):
        for line, keyword in (
            ("+class TransactionWrapper { commit() {} }\n", "transaction"),
            ("+class BackupFactory {}\n", "backup"),
            ("+const a11yMiddleware = preserveKeyboardNavigation();\n", "a11y"),
        ):
            with self.subTest(keyword=keyword):
                outcome = self.scan(line)
                self.assertIs(True, outcome["allowed"])
                self.assertIn(keyword, outcome["details"]["red_line_keywords_found"])
                self.assertTrue(outcome["details"]["hits"])
                self.assert_boundary(outcome)

    def test_no_diff_is_explicitly_not_assessed(self):
        outcome = verify_action._verify_yagni()
        self.assertIs(True, outcome["allowed"])
        self.assertEqual("not_run", outcome["details"]["scan_status"])
        self.assertEqual("not_assessed", outcome["details"]["verdict"])
        self.assertEqual(0, outcome["details"]["added_lines_scanned"])
        self.assert_boundary(outcome)

    def test_missing_path_is_an_input_error_not_an_architecture_verdict(self):
        outcome = verify_action._verify_yagni(self.root / "missing.diff")
        self.assertIs(False, outcome["allowed"])
        self.assertEqual("input_error", outcome["details"]["scan_status"])
        self.assertEqual("not_assessed", outcome["details"]["verdict"])
        self.assertTrue(outcome["details"]["scan_error"])
        self.assertEqual([], outcome["details"]["hits"])
        self.assert_boundary(outcome)

    def test_directory_path_is_reported_instead_of_raising(self):
        outcome = verify_action._verify_yagni(self.root)
        self.assertIs(False, outcome["allowed"])
        self.assertIs(True, outcome["details"]["diff_exists"])
        self.assertEqual("input_error", outcome["details"]["scan_status"])
        self.assert_boundary(outcome)

    def test_invalid_path_value_is_reported_instead_of_raising(self):
        # Platform-neutral: POSIX path APIs raise ValueError for an embedded NUL
        # ("embedded null byte") while Windows path APIs raise FileNotFoundError
        # (or another OSError) before the NUL is ever inspected. Both are input
        # errors, so only require that the exception class is recorded.
        outcome = verify_action._verify_yagni(Path("invalid\x00.diff"))
        exception_name = outcome["details"]["scan_error"].split(":", 1)[0]
        self.assertIn(exception_name, {"OSError", "ValueError", "FileNotFoundError"})
        self.assert_input_error(outcome, exception_name)

    def test_path_api_errors_are_reported_as_input_errors_instead_of_raising(self):
        # Windows rejects NUL paths inside resolve()/stat() instead of raising
        # ValueError as POSIX does. _verify_yagni must treat every such failure
        # as an input_error: no exception may escape and no verdict is made.
        # A real file is needed so the mocked failures below are the ones that
        # surface, instead of the ordinary "diff file not found" guard.
        path = self.root / "worker.diff"
        path.write_text("+class ResultWrapper {}\n", encoding="utf-8")
        cases = (
            ("resolve", OSError(22, "Invalid argument"), "OSError"),
            ("resolve", FileNotFoundError(2, "No such file or directory"), "FileNotFoundError"),
            ("resolve", ValueError("embedded null byte"), "ValueError"),
            ("stat", OSError(22, "Invalid argument"), "OSError"),
            ("stat", ValueError("invalid stat target"), "ValueError"),
            ("exists", OSError(22, "Invalid argument"), "OSError"),
            ("is_file", OSError(22, "Invalid argument"), "OSError"),
        )
        for method, error, exception_name in cases:
            with self.subTest(method=method, exception=exception_name):
                with mock.patch.object(Path, method, side_effect=error):
                    outcome = verify_action._verify_yagni(path)
                self.assert_input_error(outcome, exception_name)

    def test_unreadable_diff_is_explicit_input_error(self):
        path = self.root / "private.diff"
        path.write_text("+class ResultWrapper {}\n", encoding="utf-8")
        with mock.patch.object(Path, "read_text", side_effect=PermissionError("access denied")):
            outcome = verify_action._verify_yagni(path)
        self.assertIs(False, outcome["allowed"])
        self.assertEqual("input_error", outcome["details"]["scan_status"])
        self.assertIn("PermissionError", outcome["details"]["scan_error"])
        self.assert_boundary(outcome)

    def test_undecodable_diff_is_explicit_input_error(self):
        path = self.root / "binary.diff"
        path.write_bytes(b"+\xff\xfe\n")
        outcome = verify_action._verify_yagni(path)
        self.assertIs(False, outcome["allowed"])
        self.assertEqual("input_error", outcome["details"]["scan_status"])
        self.assertIn("UnicodeDecodeError", outcome["details"]["scan_error"])
        self.assert_boundary(outcome)

    def test_headers_and_removed_lines_are_not_added_line_findings(self):
        outcome = self.scan(
            "diff --git a/interface.ts b/interface.ts\n"
            "--- a/interface.ts\n+++ b/interface.ts\n"
            "-const authMiddleware = requireIdentity();\n+const value = 1;\n"
        )
        self.assertEqual(1, outcome["details"]["added_lines_scanned"])
        self.assertEqual([], outcome["details"]["hits"])
        self.assertEqual([], outcome["details"]["red_line_keywords_found"])
        self.assert_boundary(outcome)

    def test_empty_diff_is_only_a_completed_zero_line_scan(self):
        outcome = self.scan("")
        self.assertIs(True, outcome["allowed"])
        self.assertEqual("completed", outcome["details"]["scan_status"])
        self.assertEqual(0, outcome["details"]["added_lines_scanned"])
        self.assertEqual("advisory", outcome["details"]["verdict"])
        self.assert_boundary(outcome)

    def test_public_output_is_advisory_only(self):
        for diff in (None, self.root / "missing.diff", self.root):
            outcome = verify_action.verify_action(check="yagni", repo_path=self.root, diff_file=diff)
            self.assert_boundary(outcome)
            self.assertNotIn("recommended_agent_note", outcome)
            self.assertNotIn("router_snapshot", outcome)
