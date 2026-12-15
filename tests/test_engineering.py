"""
[INPUT]: 中英文请求、临时迁移历史和技能入口。
[OUTPUT]: 验证文档索引、只读边界及漂移判定。
[POS]: 由标准 unittest 和独立仓 CI 调用。
[PROTOCOL]: Update this header on change, then check AGENTS.md
"""
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from route_request import suggest, TOPICS


class ReadingHints(unittest.TestCase):
    def test_all_topics_reachable_from_entrypoint(self):
        entry = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        links = re.findall(r"\]\((references/[^)]+)\)", entry)
        self.assertCountEqual(links, [f"references/{name}.md" for name in TOPICS])
        for link in links:
            self.assertTrue((ROOT / link).is_file(), link)

    def test_full_reading_lists_without_side_effects(self):
        corpus = json.loads((ROOT / "evals/evals.json").read_text(encoding="utf-8"))["evals"]
        self.assertTrue(corpus)
        for case in corpus:
            with self.subTest(prompt=case["prompt"]):
                hints = suggest(case["prompt"])
                topics = [key for key in case["categories"] if key != "direct"]
                self.assertEqual(hints["next_read"], [f"references/{key}.md" for key in topics])
                self.assertTrue(hints["advisory_only"])
                self.assertFalse(hints["intent_confirmation_required"])
                self.assertFalse(any(hints["checks"].values()))

    def test_cli_never_creates_state(self):
        with TemporaryDirectory() as tmp:
            result = subprocess.run(
                [sys.executable, str(ROOT / "scripts/route_request.py"), "--text", "发布到生产环境"],
                cwd=tmp, capture_output=True, check=True,
            )
            self.assertEqual(json.loads(result.stdout)["workflow_bundle"], "production")
            self.assertEqual(list(Path(tmp).iterdir()), [])


class MigrationHistory(unittest.TestCase):
    def check_cli(self, local, remote, code, status):
        with TemporaryDirectory() as tmp:
            for name, value in (("local", local), ("remote", remote)):
                (Path(tmp) / name).write_text(json.dumps(value), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(ROOT / "scripts/check_migrations.py"),
                 "--local", "local", "--remote", "remote"], cwd=tmp, capture_output=True,
            )
            self.assertEqual(result.returncode, code, result.stderr)
            data = json.loads(result.stdout)
            self.assertEqual(data["status"], status)
            return data

    def test_order_and_prefix(self):
        self.check_cli(["001"], ["001"], 0, "aligned")
        self.check_cli(["001"], [], 1, "pending")
        self.check_cli(["a"], ["a", "b"], 1, "drift")
        self.check_cli(["a", "b"], ["b", "a"], 1, "drift")
        diff = self.check_cli(["a", "b", "c"], ["a", "c"], 1, "drift")
        self.assertEqual(diff["matched"], 1)
        self.assertEqual(diff["local_tail"], ["b", "c"])

    def test_invalid_history(self):
        for invalid in (None, {}, [42], [" "], ["x", "x"]):
            self.check_cli(["a"], invalid, 2, "invalid")
