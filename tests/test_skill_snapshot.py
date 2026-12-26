"""
[INPUT]: 发布报告目录和普通评测目录。
[OUTPUT]: 检查分发快照的排除边界。
[POS]: 两个测试入口共用同一组断言。
[PROTOCOL]: Update this header on change, then check AGENTS.md
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "skill_snapshot.py"


def load_snapshot_module():
    spec = importlib.util.spec_from_file_location("skill_snapshot_test_module", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SkillSnapshotTests(unittest.TestCase):
    def test_release_gate_output_directories_are_ignored(self):
        snapshot = load_snapshot_module()
        assert snapshot._should_ignore(Path("evals/release-gate")) is True
        assert snapshot._should_ignore(Path("evals/release-gate-v61")) is True
        assert snapshot._should_ignore(Path("evals/release-gate-custom/nested")) is True

    def test_unrelated_evals_directory_is_not_ignored(self):
        snapshot = load_snapshot_module()
        assert snapshot._should_ignore(Path("evals/manual-analysis")) is False


if __name__ == "__main__":
    unittest.main()
