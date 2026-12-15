#!/usr/bin/env python3
"""
[INPUT]: 临时 Git 仓库与实际 CLI。
[OUTPUT]: 复查合并差异中临时文件的拦截与移除。
[POS]: 独立仓和主仓 CI 共用的离线验证。
[PROTOCOL]: Update this header on change, then check AGENTS.md
"""
from __future__ import annotations

import os
import sys
import json
import subprocess
import tempfile
from pathlib import Path

import artifact_boundary_guardrail as guardrail


SCRIPT_DIR = Path(__file__).resolve().parent
GUARDRAIL_PATH = SCRIPT_DIR / "artifact_boundary_guardrail.py"


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def run_git(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo), "-c", "commit.gpgSign=false", "-c", f"core.hooksPath={os.devnull}", *args],
        env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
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

        for path in (".vidt/status.json", "pkg/.vidt/tmp.py"):
            expect(path, not guardrail.evaluate_gate(repo, [{"status": "A", "path": path}])["passed"])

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
        run_git(repo, "init", "--initial-branch=main")
        run_git(repo, "config", "user.name", "Artifact Boundary Validator")
        run_git(repo, "config", "user.email", "validator@example.com")
        (repo / "README.md").write_text("base\n", encoding="utf-8")
        run_git(repo, "add", "README.md")
        run_git(repo, "commit", "-m", "chore: initialize repo")
        run_git(repo, "checkout", "-b", "feature/test")
        (repo / "src").mkdir()
        (repo / "docs" / "progress").mkdir(parents=True)
        (repo / "src" / "app.py").write_text("print('ok')\n", encoding="utf-8")
        (repo / "docs" / "progress" / "status.md").write_text("temporary\n", encoding="utf-8")
        run_git(repo, "add", ".")
        (repo / "src/示例 文件.py").write_text("pass", encoding="utf-8")
        run_git(repo, "add", "src/示例 文件.py")
        run_git(repo, "commit", "-m", "feat: add mixed artifacts")
        _, changes = guardrail.collect_changes(repo, "main", "HEAD")
        expect("unicode_path", "src/示例 文件.py" in [c["path"] for c in changes])
        mixed = guardrail.evaluate_gate(repo, changes)
        expect(
            "mixed_git_diff_holds_until_process_artifact_removed",
            mixed["artifact_boundary_gate"]["verdict"] == "hold"
            and "docs/progress/status.md" in mixed["artifact_boundary_gate"]["blocking_paths"],
        )

    with tempfile.TemporaryDirectory(prefix="artifact-boundary-g4-") as tmp:
        repo = Path(tmp)
        run_git(repo, "init", "--initial-branch=main")
        run_git(repo, "config", "user.name", "G4 Boundary Validator")
        run_git(repo, "config", "user.email", "validator@example.com")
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
        def check_cli(code):
            check_result = subprocess.run(
                [sys.executable, str(GUARDRAIL_PATH), "--repo", str(repo), "--base-ref", "@{upstream}"],
                text=True, capture_output=True, encoding="utf-8",
            )
            check(check_result.returncode == code, check_result.stdout + check_result.stderr)
            return json.loads(check_result.stdout)["artifact_boundary_gate"]

        expect("cli_blocks_process_only_diff",
               check_cli(2)["blocking_paths"] == ["docs/progress/status.md"])

        process_path.unlink()
        (repo / "src").mkdir()
        (repo / "src" / "app.py").write_text("print('ok')\n", encoding="utf-8")
        run_git(repo, "add", "-A")
        run_git(repo, "commit", "-m", "feat: replace process state with runtime code")
        expect("cli_accepts_cleaned_diff", check_cli(0)["verdict"] == "pass")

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
