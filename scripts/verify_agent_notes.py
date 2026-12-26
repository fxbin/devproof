#!/usr/bin/env python3
"""
[INPUT]: 显式指定的项目根目录与 Git 决策基准。
[OUTPUT]: 决策链、索引、工作树一致性和本地状态的检查结果。
[POS]: 单项检查复用项目记忆解析器。非 Git 目录只核对文件格式。
[PROTOCOL]: Update this header on change, then check AGENTS.md
"""
import argparse
import json
from pathlib import Path

import agent_notes as notes
import project_memory


def verify_agent_notes(repo_root: Path) -> dict:
    root = Path(repo_root).resolve()
    owner = root / notes.NOTES
    problems = []
    count = 0
    try:
        notes.require(root.is_dir(), f"repo_root does not exist or is not a directory: {root}")
        if (root / ".git").exists():
            files, info = project_memory.inspect(root)
            owner = Path(info["notes_root"])
        else:
            files = project_memory.working_notes(root)
            notes.validate(files)
        count = len(files.keys() - {notes.INDEX})
    except (ValueError, RuntimeError, OSError) as exc:
        problems.append(str(exc))
    return {"ok": not problems, "decision": "fail" if problems else "pass",
            "repo_root": str(root), "notes_root": owner.as_posix(), "note_count": count,
            "problems": problems, "warnings": []}


def main() -> int:
    parser = argparse.ArgumentParser(description="Check project decisions.", allow_abbrev=False)
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--pretty", action="store_true")
    args = parser.parse_args()
    report = verify_agent_notes(args.repo_root)
    print(json.dumps(report, ensure_ascii=False, indent=2 if args.pretty else None))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
