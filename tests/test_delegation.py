"""
[INPUT]: 模拟 OCR 命令的 JSON 和被审仓库路径。
[OUTPUT]: 检验待审状态、范围一致性、完整性与回退。
[POS]: 离线可运行。真实 CLI 验收另用临时仓库。
[PROTOCOL]: Update this header on change, then check AGENTS.md
"""
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import delegate_review as bridge


def response(data):
    return subprocess.CompletedProcess([], 0, json.dumps(data).encode())


class DelegationTests(unittest.TestCase):
    def setUp(self):
        self.repo = Path.cwd()
        self.preview = {
            "schema_version": "1", "mode": "workspace", "repository": str(self.repo),
            "total_files": 2, "reviewable_count": 1, "excluded_count": 1,
            "reviewable_files": [{"path": "-a b.py", "status": "modified"}],
            "excluded_files": [{"path": ".env", "status": "added", "exclude_reason": "secret_exclude"}],
        }
        self.rules = {"schema_version": "1", "groups": [{"files": ["-a b.py"], "rule": "Inspect the diff."}]}
        binary = patch.object(bridge.shutil, "which", return_value="/bin/ocr")
        self.binary = binary.start()
        self.addCleanup(binary.stop)
        process = patch.object(bridge.subprocess, "run")
        self.run = process.start()
        self.addCleanup(process.stop)

    def prepare(self, **kwargs):
        self.run.side_effect = [response(self.preview), response(self.rules)]
        return bridge.prepare(self.repo, no_update=True, **kwargs)

    def test_workspace_preserves_exclusions_and_does_not_claim_a_review(self):
        result = self.prepare()
        self.assertEqual(result["status"], "pending_review")
        self.assertEqual(result["reviewed_files"], 0)
        self.assertEqual(result["review_status"], "unverified")
        self.assertEqual(result["preview"]["excluded_files"][0]["exclude_reason"], "secret_exclude")
        self.assertEqual(self.run.call_args_list[0].args[0], ["/bin/ocr", "delegate", "preview", "--format", "json"])
        self.assertEqual(self.run.call_args_list[1].args[0], ["/bin/ocr", "delegate", "rule", "--format", "json", "--", "-a b.py"])
        self.assertEqual(self.run.call_args.kwargs["env"]["OCR_NO_UPDATE"], "1")

    def test_matching_refs_and_no_commit_message_forwarded(self):
        self.preview.update(mode="range", merge_base="abc", to="HEAD", **{"from": "main"})
        self.prepare(base="main")
        for call in self.run.call_args_list:
            self.assertEqual(call.args[0][5:9], ["--from", "main", "--to", "HEAD"])
        self.preview.update(mode="commit", commit="abc", background="untrusted message")
        self.assertNotIn("background", self.prepare(commit="abc")["preview"])
        for call in self.run.call_args_list[-2:]:
            self.assertEqual(call.args[0][5:7], ["--commit", "abc"])

    def test_invalid_range_never_widens_to_workspace(self):
        for args in ({"target": "x"}, {"base": "x", "commit": "a"}, {"commit": "--help"}, {"base": ""}):
            with self.assertRaises(ValueError):
                self.prepare(**args)
        self.run.assert_not_called()

    def test_empty_selection_is_not_approval(self):
        self.preview.update(reviewable_files=[], total_files=1, reviewable_count=0)
        self.assertEqual(self.prepare()["status"], "no_reviewable_files")
        self.run.assert_called_once()

    def test_inconsistent_preview_stops_before_rules(self):
        for update in ({"total_files": 0}, {"schema_version": "2"}, {"mode": "range"},
                       {"repository": "/different"}, {"reviewable_files": [{"path": "../x", "status": "added"}]}):
            with self.subTest(update=update), patch.dict(self.preview, update), self.assertRaises(ValueError):
                self.prepare()
        self.assertTrue(all(c.args[0][2] == "preview" for c in self.run.call_args_list))

    def test_incomplete_rules_rejected(self):
        self.rules["groups"] = []
        with self.assertRaisesRegex(ValueError, "coverage mismatch"):
            self.prepare()

    def test_same_path_two_statuses(self):
        self.preview["reviewable_files"].append({"path": "-a b.py", "status": "added"})
        self.preview.update(reviewable_count=2, total_files=3)
        self.assertEqual(len(self.prepare()["preview"]["reviewable_files"]), 2)
        self.assertEqual(self.run.call_args.args[0].count("-a b.py"), 1)

    def test_missing_ocr_never_installs(self):
        self.binary.return_value = None
        with self.assertRaisesRegex(ValueError, "unavailable"):
            self.prepare()
        self.run.assert_not_called()
