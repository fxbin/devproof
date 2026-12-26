#!/usr/bin/env python3
# [INPUT]: 临时 Git 分支及提交差异。
# [OUTPUT]: 校验合并前的文件边界与决策记录。
# [POS]: 直接调用同包检查器，离线回归不访问远端。
# [PROTOCOL]: Update this header on change, then check AGENTS.md
"""Permanent regression checks for the artifact-boundary guardrail."""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path


import artifact_boundary_guardrail as guardrail
import git_workflow_guardrail as git_guardrail


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def run_git(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return (proc.stdout or "").strip()


def run() -> dict[str, object]:
    results: list[dict[str, str]] = []

    def expect(name: str, condition: bool) -> None:
        check(condition, name)
        results.append({"name": name, "status": "passed"})

    with tempfile.TemporaryDirectory(prefix="artifact-boundary-") as tmp:
        repo = Path(tmp)

        process = guardrail.evaluate_gate(
            repo,
            [{"status": "A", "path": "docs/progress/iteration-status.md"}],
        )
        expect(
            "process_only_artifact_holds",
            process["artifact_boundary_gate"]["verdict"] == "hold",
        )

        durable = guardrail.evaluate_gate(
            repo,
            [{"status": "A", "path": "src/service.py"}],
        )
        expect(
            "runtime_code_passes",
            durable["artifact_boundary_gate"]["verdict"] == "pass",
        )

        ambiguous = guardrail.evaluate_gate(
            repo,
            [{"status": "A", "path": "notes/idea.md"}],
        )
        expect(
            "ambiguous_document_fails_closed",
            ambiguous["artifact_boundary_gate"]["verdict"] == "hold",
        )

        promotion = {
            "notes/idea.md": {
                "path": "notes/idea.md",
                "work_order_ref": "issue #123",
                "rationale": "approved long-lived operating contract",
                "owner": "platform-team",
                "verifier": "independent-reviewer",
            }
        }
        promoted = guardrail.evaluate_gate(
            repo,
            [{"status": "A", "path": "notes/idea.md"}],
            promotions=promotion,
        )
        expect(
            "explicit_promotion_passes",
            promoted["artifact_boundary_gate"]["verdict"] == "pass"
            and promoted["artifact_boundary_gate"]["changed_artifacts"][0]["class"] == "promoted",
        )

        deletion = guardrail.evaluate_gate(
            repo,
            [{"status": "D", "path": "docs/progress/old-status.md"}],
        )
        expect(
            "deleting_process_artifact_does_not_block",
            deletion["artifact_boundary_gate"]["verdict"] == "pass",
        )

        skill_root = repo / "demo-skill"
        (skill_root / "references").mkdir(parents=True)
        (skill_root / "SKILL.md").write_text("# Demo skill\n", encoding="utf-8")
        (skill_root / "references" / "protocol.md").write_text("# Protocol\n", encoding="utf-8")
        skill_class, _ = guardrail.classify_path(repo, "demo-skill/references/protocol.md")
        expect("skill_reference_is_durable", skill_class == "durable-repository-truth")

    with tempfile.TemporaryDirectory(prefix="artifact-boundary-git-") as tmp:
        repo = Path(tmp)
        run_git(repo, "init")
        run_git(repo, "config", "user.name", "Artifact Boundary Validator")
        run_git(repo, "config", "user.email", "validator@example.com")
        run_git(repo, "checkout", "-b", "main")
        (repo / "README.md").write_text("base\n", encoding="utf-8")
        run_git(repo, "add", "README.md")
        run_git(repo, "commit", "-m", "chore: initialize repo")
        run_git(repo, "checkout", "-b", "feature/test")
        (repo / "src").mkdir()
        (repo / "docs" / "progress").mkdir(parents=True)
        (repo / "src" / "app.py").write_text("print('ok')\n", encoding="utf-8")
        (repo / "docs" / "progress" / "status.md").write_text("temporary\n", encoding="utf-8")
        run_git(repo, "add", ".")
        run_git(repo, "commit", "-m", "feat: add mixed artifacts")
        _, changes = guardrail.collect_changes(repo, "main", "HEAD")
        mixed = guardrail.evaluate_gate(repo, changes)
        expect(
            "mixed_git_diff_holds_until_process_artifact_removed",
            mixed["artifact_boundary_gate"]["verdict"] == "hold"
            and "docs/progress/status.md" in mixed["artifact_boundary_gate"]["blocking_paths"],
        )

    with tempfile.TemporaryDirectory(prefix="artifact-boundary-g4-") as tmp:
        repo = Path(tmp)
        run_git(repo, "init")
        run_git(repo, "config", "user.name", "G4 Boundary Validator")
        run_git(repo, "config", "user.email", "validator@example.com")
        run_git(repo, "checkout", "-b", "main")
        (repo / "README.md").write_text("base\n", encoding="utf-8")
        run_git(repo, "add", "README.md")
        run_git(repo, "commit", "-m", "chore: initialize repo")
        run_git(repo, "branch", "feature-upstream")
        run_git(repo, "checkout", "-b", "feature/g4")
        run_git(repo, "branch", "--set-upstream-to=feature-upstream")

        (repo / "docs" / "progress").mkdir(parents=True)
        process_path = repo / "docs" / "progress" / "status.md"
        process_path.write_text("temporary\n", encoding="utf-8")
        run_git(repo, "add", ".")
        run_git(repo, "commit", "-m", "docs: add temporary status")
        try:
            git_guardrail.validate_g4(repo)
        except RuntimeError as exc:
            g4_hold = "Artifact boundary gate hold" in str(exc)
        else:
            g4_hold = False
        expect("g4_automatically_blocks_process_only_diff", g4_hold)

        process_path.unlink()
        (repo / "src").mkdir()
        (repo / "src" / "app.py").write_text("print('ok')\n", encoding="utf-8")
        run_git(repo, "add", "-A")
        run_git(repo, "commit", "-m", "feat: replace process state with runtime code")
        g4_pass = git_guardrail.validate_g4(repo)
        expect(
            "g4_passes_after_process_only_artifact_is_removed",
            g4_pass["artifact_boundary_gate"]["verdict"] == "pass"
            and g4_pass["artifact_boundary_gate"]["process_only_remaining_in_merge_diff"] is False,
        )

    return {"ok": True, "passed": len(results), "results": results}


def main() -> None:
    try:
        result = run()
        exit_code = 0
    except Exception as exc:
        result = {"ok": False, "error": str(exc)}
        exit_code = 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(exit_code)


if __name__ == "__main__":
    main()
