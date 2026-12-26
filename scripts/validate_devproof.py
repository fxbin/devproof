#!/usr/bin/env python3
# [INPUT]: 入口、阅读用例、资料目录和隔离副本中的测试。
# [OUTPUT]: 报告结构、资料和测试结果。仅显式结构检查跳过单测。
# [POS]: 为校验命令和基准报告提供同一隔离测试入口。
# [PROTOCOL]: Update this header on change, then check AGENTS.md
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from xml.etree import ElementTree

import yaml

from route_request import suggest
from skill_snapshot import _should_ignore, copy_skill_snapshot

ROOT = Path(__file__).resolve().parents[1]


def inspect_package():
    errors = []
    entry = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    front = yaml.safe_load(entry.split("---", 2)[1])
    interface = yaml.safe_load((ROOT / "agents/openai.yaml").read_text(encoding="utf-8"))["interface"]
    if front["name"] != "devproof" or "$devproof" not in interface["default_prompt"]:
        errors.append("Skill name and activation prompt must match")
    for directory, children, files in os.walk(ROOT):
        folder = Path(directory)
        children[:] = [name for name in children if not _should_ignore((folder / name).relative_to(ROOT))]
        members = {name for name in files if not _should_ignore((folder / name).relative_to(ROOT))}
        if "AGENTS.md" not in members:
            errors.append(f"Missing AGENTS.md in {folder.relative_to(ROOT)}")
            continue
        index = (folder / "AGENTS.md").read_text(encoding="utf-8")
        listed = set(re.findall(r"^- `([^`]+)`", index, re.MULTILINE))
        actual = {name + "/" for name in children} | (members - {"AGENTS.md"})
        for mismatch in sorted(listed ^ actual):
            errors.append(f"Directory map mismatch: {folder.relative_to(ROOT)}/{mismatch}")
        for name in sorted(members):
            if not name.endswith(".md"):
                continue
            doc = folder / name
            for link in re.findall(r"\]\(([^)]+)\)", doc.read_text(encoding="utf-8")):
                if "://" in link or link.startswith("#"):
                    continue
                target = (doc.parent / link.split("#")[0]).resolve()
                if not target.is_relative_to(ROOT) or not target.is_file():
                    errors.append(f"{doc.name}: invalid local link {link}")
    return errors


def check_cases():
    cases = []
    corpus = json.loads((ROOT / "evals/evals.json").read_text(encoding="utf-8"))["evals"]
    if not corpus or len({row["id"] for row in corpus}) != len(corpus):
        raise ValueError("Expected nonempty cases with unique IDs")
    for row in corpus:
        paths = [p for p in row["files"] if p.startswith("references/")]
        failures = [f"Missing {name}" for name in row["files"] if not (ROOT / name).is_file()]
        if suggest(row["prompt"]) != {"view": "reading-hints/v1", "advisory_only": True, "next_read": paths}:
            failures.append("Reading list or advisory contract changed")
        cases.append({"id": row["id"], "prompt": row["prompt"], "failures": failures, "passed": not failures})
    return cases


def run_package_tests():
    """报告写在临时副本外。没有实际执行的测试时，禁止返回成功。"""
    with tempfile.TemporaryDirectory() as tmp:
        folder = copy_skill_snapshot(Path(tmp) / "devproof")
        xml = Path(tmp) / "tests.xml"
        command = [sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider",
                   "--junitxml=../tests.xml", "tests"]
        env = os.environ.copy()
        env.pop("PYTEST_ADDOPTS", None)
        run = subprocess.run(command, cwd=folder, env=env, text=True, encoding="utf-8",
                             errors="replace", capture_output=True)
        count = 0
        if xml.is_file():
            count = sum(case.find("skipped") is None for case in ElementTree.parse(xml).iter("testcase"))
        if not count and not run.returncode:
            run.returncode = 1
            run.stderr += "No package tests executed."
        return run, count


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pretty", action="store_true")
    parser.add_argument("--structure-only", action="store_true", help="Check package and reading lists only.")
    args = parser.parse_args()
    errors = inspect_package()
    cases = check_cases()
    errors.extend(f"{c['id']}: {c['failures']}" for c in cases if not c["passed"])
    count = None
    if not args.structure_only:
        run, count = run_package_tests()
        if run.returncode:
            errors.append(run.stdout + run.stderr)
    print(json.dumps({"ok": not errors, "cases": len(cases), "tests": count, "errors": errors},
                     indent=2 if args.pretty else None))
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
