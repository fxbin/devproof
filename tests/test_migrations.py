"""
[INPUT]: 临时目录下两份有序迁移历史。
[OUTPUT]: 核对一致、待执行、分叉和无效输入。
[POS]: 直接调用分发脚本，不连接数据库。
[PROTOCOL]: Update this header on change, then check AGENTS.md
"""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]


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
