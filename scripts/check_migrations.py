#!/usr/bin/env python3
"""
[INPUT]: 本地和远端的有序迁移 ID 数组。
[OUTPUT]: 返回共同前缀、差异、待执行或漂移状态。
[POS]: 离线比较线性历史，不连接或修改数据库。
[PROTOCOL]: Update this header on change, then check AGENTS.md
"""
import argparse
import json
from pathlib import Path


def read_ids(path: Path) -> list[str]:
    ids = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(ids, list) or any(
        not isinstance(item, str) or not item or item != item.strip() for item in ids
    ):
        raise ValueError(f"{path}: expected an ordered JSON array of nonblank, trimmed strings")
    if len(ids) != len(set(ids)):
        raise ValueError(f"{path}: duplicate migration ID")
    return ids


def compare(local: list[str], remote: list[str]) -> dict:
    matched = 0
    for expected, applied in zip(local, remote):
        if expected != applied:
            break
        matched += 1
    status = "aligned"
    if matched < len(remote):
        status = "drift"
    elif matched < len(local):
        status = "pending"
    return dict(status=status, matched=matched, local_tail=local[matched:], remote_tail=remote[matched:])


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare two linear migration histories offline.")
    parser.add_argument("--local", type=Path, required=True)
    parser.add_argument("--remote", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = compare(read_ids(args.local), read_ids(args.remote))
    except (OSError, ValueError) as error:
        print(json.dumps({"status": "invalid", "error": str(error)}))
        return 2
    print(json.dumps(result))
    return 0 if result["status"] == "aligned" else 1


if __name__ == "__main__":
    raise SystemExit(main())
