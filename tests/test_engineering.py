"""
[INPUT]: 中英文请求、临时迁移历史和技能入口。
[OUTPUT]: 验证工程原则、文档索引、只读边界及漂移判定。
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
        self.assertCountEqual(links, [f"references/{name}.md" for name in (*TOPICS, "engineering-principles")])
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

    def test_principles_follow_decision_not_tool_name(self):
        cases = [
            ("设计一个新的搜索功能", ["first-principles", "occam"]),
            ("优化搜索 p95 延迟", ["first-principles"]),
            ("优化搜索 p95 延迟，看两个模块各自贡献多少", ["first-principles", "ablation"]),
            ("Compare p95 before and after with no ablation study", ["first-principles"]),
            ("Please explain first principles in a sentence.", []),
            ("Should we add a comma here?", []),
            ("不做代码审查，只对比性能基线", ["first-principles"]),
            ("多次修复还是失败", ["first-principles"]),
            ("审查这个 PR", ["occam"]),
            ("逐项关闭预加载看影响", ["ablation"]),
            ("只读核对数据库迁移历史", []),
            ("只改按钮文字，不用 OpenCodeReview。", []),
            ("Review this PR without OpenCodeReview.", ["occam"]),
            ("修改推荐策略，分别看留存和转化的效果", []),
            ("缓存和预取一起上线了，怎么知道是哪一个让首页变快了？", ["ablation"]),
            ("Redis or Postgres for our search cache?", ["first-principles", "occam"]),
            ("原始 420 ms，开 A 和 B 后 300 ms，关 A 为 395 ms，关 B 为 355 ms。", ["ablation"]),
            ("只改 Redis 配置项的注释", []),
            ("解释第一性原理，然后审查这个 PR", ["occam"]),
            ("请不要做消融实验，只修复按钮样式", []),
        ]
        for prompt, expected in cases:
            with self.subTest(prompt=prompt):
                self.assertEqual(suggest(prompt)["principles"], expected)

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
