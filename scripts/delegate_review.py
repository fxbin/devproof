#!/usr/bin/env python3
"""
[INPUT]: Git 仓库根目录、审查范围和本机 OpenCodeReview CLI。
[OUTPUT]: 输出待审清单或回退原因。两者均标为未核验。
[POS]: 由 ocr_update 选择兼容版本。实际审查由宿主执行。
[PROTOCOL]: Update this header on change, then check AGENTS.md
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

if __name__ == "__main__":
    sys.dont_write_bytecode = True
import ocr_update


def delegate(binary, repo, action, options, paths=(), timeout=90):
    command = [binary, "delegate", action, "--format", "json", *options]
    if paths:
        command.extend(["--", *paths])
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["OCR_NO_UPDATE"] = "1"
    result = subprocess.run(command, cwd=repo, env=env, stdin=subprocess.DEVNULL,
                            capture_output=True, timeout=timeout, check=False)
    if result.returncode:
        raise ValueError(f"ocr delegate {action} failed (exit {result.returncode})")
    data = json.loads(result.stdout)
    if not isinstance(data, dict) or data.get("schema_version") != "1":
        raise ValueError(f"unsupported {action} response")
    return data


def prepare(repo, base=None, target=None, commit=None, no_update=False):
    binary = shutil.which("ocr")
    if not binary:
        raise ValueError("ocr CLI unavailable")
    if target is not None and base is None:
        raise ValueError("--to requires --from")
    if commit is not None and base is not None:
        raise ValueError("select either a range or a commit")
    if any(not ref.strip() or ref.startswith("-") for ref in (base, target, commit) if ref is not None):
        raise ValueError("invalid Git reference")

    def review(selected):
        return plan_review(selected, repo, base, target, commit)

    return ocr_update.run(binary, review, plan_review, disabled=no_update)


def plan_review(binary, repo, base, target, commit, timeout=90):
    options, mode = [], "workspace"
    if commit:
        options, mode = ["--commit", commit], "commit"
    elif base:
        options, mode = ["--from", base, "--to", target or "HEAD"], "range"

    plan = delegate(binary, repo, "preview", options, timeout=timeout)
    if plan["mode"] != mode or Path(plan["repository"]).resolve() != repo.resolve():
        raise ValueError("unexpected repository or comparison mode")
    if mode == "range" and (not plan.get("merge_base") or plan["from"] != base or plan["to"] != (target or "HEAD")):
        raise ValueError("unexpected comparison range")
    if mode == "commit" and plan["commit"] != commit:
        raise ValueError("unexpected commit")
    files, excluded = plan["reviewable_files"], plan["excluded_files"]
    if not isinstance(files, list) or not isinstance(excluded, list):
        raise ValueError("missing file lists")
    if (len(files), len(excluded), len(files) + len(excluded)) != (
            plan["reviewable_count"], plan["excluded_count"], plan["total_files"]):
        raise ValueError("inconsistent preview totals")
    # 同一路径可以先被删除，再作为未跟踪文件出现。完整清单保留状态。
    for item in files + excluded:
        path = item["path"]
        if not isinstance(path, str) or not path or Path(path).is_absolute() or ".." in Path(path).parts or not item["status"]:
            raise ValueError("invalid file identity")
    if any(not item.get("exclude_reason") for item in excluded):
        raise ValueError("missing exclusion reason")
    paths = list(dict.fromkeys(item["path"] for item in files))
    groups = []
    for start in range(0, len(paths), 40):
        batch = paths[start:start + 40]
        rules = delegate(binary, repo, "rule", options, batch, timeout=timeout)["groups"]
        if not isinstance(rules, list) or any(not isinstance(g.get("rule"), str) or not g["rule"].strip()
                                              or not isinstance(g["files"], list) for g in rules):
            raise ValueError("invalid rule group")
        if sorted(p for g in rules for p in g["files"]) != sorted(batch):
            raise ValueError("rule coverage mismatch")
        for group in rules:
            groups.append({"files": group["files"], "rule": group["rule"], "source": group.get("source")})
    # 不转发提交说明或背景文本，不把文件选择视为审查通过。
    plan.pop("background", None)
    return {"status": "pending_review" if files else "no_reviewable_files",
            "preview": plan, "rule_groups": groups, "reviewed_files": 0, "review_status": "unverified"}


def main():
    parser = argparse.ArgumentParser(description="Prepare a host-led review without invoking an OCR model.")
    parser.add_argument("--repo", type=Path, required=True, help="Git repository root")
    parser.add_argument("--from", dest="base")
    parser.add_argument("--to", dest="target")
    parser.add_argument("--commit")
    parser.add_argument("--no-update", action="store_true", help="Use PATH only. Skip update checks and cache writes.")
    args = parser.parse_args()
    try:
        result = prepare(**vars(args))
    except ocr_update.REVIEW_ERRORS as exc:
        print(json.dumps({"status": "host_fallback", "reviewed_files": 0, "review_status": "unverified", "reason": str(exc)}))
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
