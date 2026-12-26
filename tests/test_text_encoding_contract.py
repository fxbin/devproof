# [INPUT]: Python 源文件与非 UTF-8 环境。
# [OUTPUT]: 检查显式文本编码。
# [POS]: 覆盖跨平台读写回归。
# [PROTOCOL]: Update this header on change, then check AGENTS.md
"""Contract guard: text file I/O must never rely on the platform default encoding.

This module pins the fix in two independent ways:

1. Static AST guard: every ``Path.read_text()`` call under
   ``devproof`` and every ``Path.write_text()`` call under
   ``scripts/`` must pass an explicit ``encoding`` keyword.
2. Dynamic proof in a subprocess whose *default* text encoding is not UTF-8
   (``PYTHONUTF8=0``, ``PYTHONCOERCECLOCALE=0``, ``LC_ALL=C``): an unencoded
   read of a Chinese file fails as a control, while the explicit-encoding read
   and an existing production reader/serializer succeed.  macOS/Linux provide
   the C locale needed for this; Windows cp936 hosts exercise the same control
   natively.
"""

from __future__ import annotations

import ast
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SKILL_DIR = Path(__file__).resolve().parents[1]
_IGNORED_DIRS = {"__pycache__", ".git", ".pytest_cache"}


def _python_files() -> list[Path]:
    return [
        path
        for path in sorted(SKILL_DIR.rglob("*.py"))
        if not _IGNORED_DIRS.intersection(path.parts)
    ]


def _declares_encoding(call: ast.Call) -> bool:
    for keyword in call.keywords:
        if keyword.arg != "encoding":
            continue
        if isinstance(keyword.value, ast.Constant) and keyword.value.value is None:
            return False
        return True
    return False


def _text_io_calls(path: Path) -> list[tuple[str, int, bool]]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    calls: list[tuple[str, int, bool]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if not isinstance(node.func, ast.Attribute):
            continue
        if node.func.attr not in {"read_text", "write_text"}:
            continue
        calls.append((node.func.attr, node.lineno, _declares_encoding(node)))
    return calls


class ExplicitTextEncodingContractTests(unittest.TestCase):
    def test_every_read_text_call_declares_utf8_encoding(self):
        missing = [
            f"{path.relative_to(SKILL_DIR)}:{lineno}"
            for path in _python_files()
            for attr, lineno, declared in _text_io_calls(path)
            if attr == "read_text" and not declared
        ]
        self.assertEqual(
            [],
            missing,
            "Path.read_text() must pass encoding='utf-8' so Chinese Windows "
            "(cp936) hosts do not raise UnicodeDecodeError: " + ", ".join(missing),
        )

    def test_every_scripts_write_text_call_declares_encoding(self):
        missing = [
            f"{path.relative_to(SKILL_DIR)}:{lineno}"
            for path in _python_files()
            if path.relative_to(SKILL_DIR).parts[0] == "scripts"
            for attr, lineno, declared in _text_io_calls(path)
            if attr == "write_text" and not declared
        ]
        self.assertEqual(
            [],
            missing,
            "scripts/*.py Path.write_text() must pass encoding='utf-8': " + ", ".join(missing),
        )

    def test_static_guard_surface_is_not_vacuous(self):
        files = _python_files()
        read_calls = 0
        script_write_calls = 0
        for path in files:
            for attr, _lineno, _declared in _text_io_calls(path):
                if attr == "read_text":
                    read_calls += 1
                elif path.relative_to(SKILL_DIR).parts[0] == "scripts":
                    script_write_calls += 1
        for folder in ("scripts", "tests"):
            self.assertTrue(set((SKILL_DIR / folder).glob("*.py")).issubset(set(files)))
        self.assertIn(SKILL_DIR / "scripts" / "project_memory.py", files)
        self.assertGreater(read_calls, 0)
        self.assertGreater(script_write_calls, 0)

    def test_production_reader_survives_a_non_utf8_default_encoding(self):
        child = r"""
import json
import locale
import sys
from pathlib import Path

skill_dir = Path(sys.argv[1])
sys.path.insert(0, str(skill_dir / "scripts"))

template = skill_dir / "evals" / "evals.json"
result = {
    "utf8_mode": sys.flags.utf8_mode,
    "preferred": locale.getpreferredencoding(False),
}
try:
    template.read_text()
except UnicodeDecodeError:
    result["control_unencoded_read_failed"] = True
else:
    result["control_unencoded_read_failed"] = False

explicit = template.read_text(encoding="utf-8")
result["explicit_read_ok"] = True
result["cjk_survived"] = any("\u4e00" <= char <= "\u9fff" for char in explicit)

from verify_completion_evidence import load_completion_evidence
payload = load_completion_evidence(skill_dir / "assets" / "completion-evidence-template.json")
result["production_reader_ok"] = payload["schema_version"] == "completion-evidence/v1"
result["production_reader_detail"] = payload["schema_version"]
print(json.dumps(result))
"""
        env = dict(os.environ)
        env.update(
            {
                "PYTHONUTF8": "0",
                "PYTHONCOERCECLOCALE": "0",
                "LC_ALL": "C",
                "LANG": "C",
                "LANGUAGE": "C",
                "PYTHONIOENCODING": "utf-8",
            }
        )
        completed = subprocess.run(
            [sys.executable, "-c", child, str(SKILL_DIR)],
            cwd=SKILL_DIR,
            env=env,
            capture_output=True,
            text=True,
            timeout=180,
        )
        self.assertEqual(
            0,
            completed.returncode,
            f"non-UTF-8-default subprocess failed:\nstdout={completed.stdout}\nstderr={completed.stderr}",
        )
        payload = json.loads(completed.stdout.strip().splitlines()[-1])

        preferred = payload["preferred"].lower().replace("-", "")
        if preferred in {"utf8", "utf8mb4"}:
            # The interpreter refused to expose a non-UTF-8 default encoding.
            # Windows cp936 hosts are the real target and always exercise the
            # control natively; on such a platform this branch is unreachable.
            self.skipTest(
                "could not force a non-UTF-8 default text encoding on this host; "
                "static guard still applies and Windows cp936 CI covers the control"
            )
        self.assertEqual(0, payload["utf8_mode"], "UTF-8 mode must be disabled for this proof")
        self.assertTrue(
            payload["control_unencoded_read_failed"],
            "control failed: an unencoded read did not raise in this locale, so the "
            "non-UTF-8 simulation is not meaningful",
        )
        self.assertTrue(payload["explicit_read_ok"])
        self.assertTrue(payload["cjk_survived"], "explicit UTF-8 read lost the Chinese content")
        self.assertTrue(
            payload["production_reader_ok"],
            f"production reader failed under non-UTF-8 default: {payload['production_reader_detail']}",
        )

    def test_explicit_utf8_encoding_is_honoured_instead_of_locale_default(self):
        # Equivalence proof for hosts where the locale cannot be forced: an
        # explicit encoding= must be used verbatim, not silently replaced by the
        # platform default. GBK bytes are not valid UTF-8, so reading them as
        # UTF-8 must fail instead of "succeeding" through a cp936 fallback.
        with tempfile.TemporaryDirectory(prefix="devproof-encoding-") as temporary:
            root = Path(temporary)
            utf8_file = root / "utf8.txt"
            utf8_file.write_bytes("中文模板：失败模式分类\n".encode("utf-8"))
            self.assertEqual(
                "中文模板：失败模式分类\n",
                utf8_file.read_text(encoding="utf-8"),
            )
            gbk_file = root / "gbk.txt"
            gbk_file.write_bytes("中文模板：失败模式分类\n".encode("gbk"))
            with self.assertRaises(UnicodeDecodeError):
                gbk_file.read_text(encoding="utf-8")
            self.assertEqual(
                "中文模板：失败模式分类\n",
                gbk_file.read_text(encoding="gbk"),
            )


if __name__ == "__main__":
    unittest.main()
