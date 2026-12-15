#!/usr/bin/env python3
"""
[INPUT]: 技能入口、委托组件、相对链接与 unittest 用例。
[OUTPUT]: 汇总文件检查和实际测试结果。失败返回非零。
[POS]: 主仓、独立仓和发布预检共用入口。
[PROTOCOL]: Update this header on change, then check AGENTS.md
"""
import argparse
import io
import json
from pathlib import Path
import re
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]


def inspect_package() -> list[str]:
    errors = []
    entry = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    front = yaml.safe_load(entry.split("---", 2)[1])
    interface = yaml.safe_load((ROOT / "agents/openai.yaml").read_text(encoding="utf-8"))["interface"]
    if front["name"] != "devproof" or "$" + front["name"] not in interface["default_prompt"]:
        errors.append("Skill name and activation prompt must match")
    for name in ("scripts/delegate_review.py", "scripts/ocr_update.py", "assets/skill-review.json", "references/review.md"):
        if not (ROOT / name).is_file():
            errors.append(f"Missing review component: {name}")
    docs = [ROOT / "SKILL.md", ROOT / "README.md", *ROOT.glob("references/*.md"), *ROOT.glob("docs/*.md")]
    for doc in docs:
        for link in re.findall(r"\]\(([^)]+)\)", doc.read_text(encoding="utf-8")):
            if "://" in link or link.startswith("#"):
                continue
            target = (doc.parent / link.split("#")[0]).resolve()
            if not target.is_relative_to(ROOT) or not target.exists():
                errors.append(f"{doc.name}: invalid local link {link}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Check package links and run the local test suite.")
    parser.add_argument("--pretty", action="store_true")
    args = parser.parse_args()
    errors = inspect_package()
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
    output = io.StringIO()
    result = unittest.TextTestRunner(stream=output).run(suite)
    if not result.wasSuccessful() or not result.testsRun or result.skipped:
        errors.append(output.getvalue())
    print(json.dumps({"ok": not errors, "tests": result.testsRun, "errors": errors},
                     ensure_ascii=False, indent=2 if args.pretty else None))
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
