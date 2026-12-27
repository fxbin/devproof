# [INPUT]: 显式指定的交付目录、契约、差异、决策目录或证据路径。
# [OUTPUT]: 按请求核对文件清单和字节摘要或执行单项核验。
# [POS]: 复用已有核验器，不创建状态文件，不授权发布。
# [PROTOCOL]: Update this header on change, then check AGENTS.md
import argparse
import hashlib
import json
import os
from pathlib import Path
import re

from request_intents import release_review_requested
from verify_agent_notes import verify_agent_notes


YAGNI_PATTERNS = [
    {"pattern": r"interface\s+\w+", "label": "new interface"},
    {"pattern": r"class\s+\w+Factory", "label": "new factory class"},
    {"pattern": r"abstract\s+class\s+\w+", "label": "new abstract class"},
    {"pattern": r"middleware", "label": "new middleware"},
    {"pattern": r"class\s+\w+Adapter", "label": "new adapter"},
    {"pattern": r"class\s+\w+Proxy", "label": "new proxy"},
    {"pattern": r"class\s+\w+Wrapper", "label": "new wrapper"},
]

YAGNI_RED_LINE_KEYWORDS = [
    "security",
    "auth",
    "encrypt",
    "decrypt",
    "a11y",
    "accessibility",
    "transaction",
    "backup",
    "idempotent",
    "sanitize",
    "validate",
    "escape",
]


def _verify_yagni(
    diff_file: Path | None = None,
) -> dict[str, object]:
    """Scan added-line hints without deciding abstraction necessity or safety."""
    details: dict[str, object] = {
        "diff_file": str(diff_file) if diff_file is not None else "",
        "diff_exists": False,
        "added_lines_scanned": 0,
        "hits": [],
        "red_line_keywords_found": [],
        "scan_status": "not_run",
        "scan_error": "",
        "scan_scope": "added-line-patterns-only",
        "verdict": "not_assessed",
        "necessity_assessed": False,
        "normal_verification_required": True,
    }
    allowed = True
    summary = "No diff provided; YAGNI advisory scan not run. Necessity and safety remain unassessed."
    next_step = "Provide --diff-file if this scan is required; keep normal verification in place."

    if diff_file is not None:
        try:
            diff_path = diff_file.resolve()
            diff_path.stat()
            details["diff_exists"] = diff_path.exists()
            if not details["diff_exists"]:
                raise FileNotFoundError(f"Diff file not found: {diff_path}")
            if not diff_path.is_file():
                raise IsADirectoryError(f"Diff path is not a regular file: {diff_path}")
            content = diff_path.read_text(encoding="utf-8")
        except (OSError, ValueError, RuntimeError) as exc:
            allowed = False
            details["scan_status"] = "input_error"
            details["scan_error"] = f"{type(exc).__name__}: {exc}"
            summary = "YAGNI scan input error; scan not completed. No necessity or safety verdict was made."
            next_step = "Fix the diff input and rerun the scan; keep normal verification in place."
        else:
            added_lines = [
                line[1:] for line in content.splitlines()
                if line.startswith("+") and not line.startswith("+++")
            ]
            added_content_lower = "\n".join(added_lines).lower()
            details["red_line_keywords_found"] = [
                keyword for keyword in YAGNI_RED_LINE_KEYWORDS
                if keyword in added_content_lower
            ]
            hits: list[dict[str, str]] = []
            for item in YAGNI_PATTERNS:
                regex = re.compile(item["pattern"], re.IGNORECASE)
                for line in added_lines:
                    match = regex.search(line)
                    if match:
                        hits.append({
                            "label": item["label"],
                            "match": match.group(),
                            "context": line.strip()[:120],
                        })
            details.update({
                "added_lines_scanned": len(added_lines),
                "hits": hits,
                "scan_status": "completed",
                "verdict": "advisory",
            })
            if hits:
                summary = f"YAGNI advisory scan found {len(hits)} abstraction hint(s); necessity and safety remain unassessed."
                next_step = "Review hints against actual requirements and usage before proposing changes; keep normal verification in place."
            else:
                summary = "No configured abstraction pattern matched the added lines; necessity and safety remain unassessed."
                next_step = "Continue normal verification; no pattern hits do not establish YAGNI compliance or safety."

    return {
        "allowed": allowed,
        "summary": summary,
        "details": details,
        "recommended_next_step": next_step,
    }


def _verify_contract_lock(
    contract_spec: Path | None = None,
) -> dict[str, object]:
    if not contract_spec:
        return {
            "allowed": False,
            "summary": "Missing --contract-spec. Cannot verify the requested contract lock.",
            "details": {
                "contract_spec": "",
                "spec_exists": False,
                "signatures_complete": False,
                "both_accepted": False,
                "missing_parties": [],
                "content_consistent": False,
                "content_mismatches": [],
                "parse_error": "",
            },
            "recommended_next_step": "Provide --contract-spec to enable contract lock verification.",
        }

    spec_path = contract_spec.resolve() if contract_spec.is_absolute() else Path.cwd() / contract_spec
    spec_exists = spec_path.exists()
    signatures_complete = False
    both_accepted = False
    missing_parties: list[str] = []
    content_consistent = False
    content_mismatches: list[str] = []
    parse_error = ""

    if spec_exists:
        try:
            spec_data = json.loads(spec_path.read_text(encoding="utf-8"))
        except (ValueError, OSError) as exc:
            spec_data = {}
            parse_error = f"{type(exc).__name__}: {exc}"
        signatures = spec_data.get("signatures", {}) if isinstance(spec_data, dict) else {}
        frontend = signatures.get("frontend_lead", {}) if isinstance(signatures, dict) else {}
        backend = signatures.get("backend_lead", {}) if isinstance(signatures, dict) else {}
        if not isinstance(frontend, dict) or not frontend:
            missing_parties.append("frontend_lead")
        if not isinstance(backend, dict) or not backend:
            missing_parties.append("backend_lead")
        signatures_complete = len(missing_parties) == 0
        if signatures_complete:
            both_accepted = frontend.get("accepted") is True and backend.get("accepted") is True
        fields = spec_data.get("fields") if isinstance(spec_data, dict) else None
        if isinstance(fields, dict) and ("frontend" in fields or "backend" in fields):
            frontend_fields = fields.get("frontend", {})
            backend_fields = fields.get("backend", {})
            if not all(isinstance(side, dict) and side for side in (frontend_fields, backend_fields)):
                content_mismatches.append("fields.frontend and fields.backend must both be nonempty objects")
            else:
                frontend_keys = set(str(key) for key in frontend_fields)
                backend_keys = set(str(key) for key in backend_fields)
                if frontend_keys != backend_keys:
                    content_mismatches.append(
                        "field names differ: "
                        f"frontend={sorted(frontend_keys)}, backend={sorted(backend_keys)}"
                    )
                for field_name in sorted(frontend_keys & backend_keys):
                    if frontend_fields.get(field_name) != backend_fields.get(field_name):
                        content_mismatches.append(
                            f"field '{field_name}' type differs: "
                            f"frontend={frontend_fields.get(field_name)!r}, "
                            f"backend={backend_fields.get(field_name)!r}"
                        )
            content_consistent = len(content_mismatches) == 0
        else:
            # Canonical contract-spec/v1 has one shared request/response schema.
            content_consistent = bool(
                isinstance(spec_data, dict)
                and isinstance(spec_data.get("request_schema"), dict)
                and isinstance(spec_data.get("response_schema"), dict)
                and spec_data["request_schema"] and spec_data["response_schema"]
            )
            if not content_consistent and not parse_error:
                content_mismatches.append(
                    "contract must provide canonical request_schema/response_schema or comparable frontend/backend fields"
                )

    if not spec_exists:
        summary = "Contract-spec file not found; contract lock failed."
        next_step = "Create and co-sign contract-spec before implementation."
    elif not signatures_complete:
        summary = f"Contract-spec signatures incomplete; missing: {', '.join(missing_parties)}."
        next_step = "Require both frontend_lead and backend_lead to sign the contract-spec."
    elif not both_accepted:
        summary = "Contract-spec signatures exist but not both accepted; contract lock failed."
        next_step = "Re-negotiate contract terms; both parties must set accepted=true."
    elif not content_consistent:
        summary = "Contract-spec signatures are accepted but the contract content is invalid or inconsistent."
        next_step = "Align frontend/backend field names and types, or provide the canonical shared request/response schema, then re-sign."
    else:
        summary = "Contract lock passed: contract-spec content is consistent and both parties signed."
        next_step = "Proceed with normal verification."

    return {
        "allowed": spec_exists and signatures_complete and both_accepted and content_consistent,
        "summary": summary,
        "details": {
            "contract_spec": str(contract_spec),
            "spec_exists": spec_exists,
            "signatures_complete": signatures_complete,
            "both_accepted": both_accepted,
            "missing_parties": missing_parties,
            "content_consistent": content_consistent,
            "content_mismatches": content_mismatches,
            "parse_error": parse_error,
        },
        "recommended_next_step": next_step,
    }


def delivery_identity(folder, expected):
    """核对整个交付目录，不执行文件或把摘要相同当作行为验收。"""
    if not folder or folder.is_symlink() or not folder.is_dir():
        raise ValueError("Specify a regular --delivery-dir")
    files = {}

    def fail(error):
        raise error

    for parent, dirs, names in os.walk(folder, onerror=fail):
        for name in dirs + names:
            path = Path(parent) / name
            if path.is_symlink() or name.lower() in {".git", ".agents"}:
                raise ValueError(f"Unexpected link or private directory: {path}")
        for name in names:
            path = Path(parent) / name
            if not path.is_file():
                raise ValueError(f"Expected regular file: {path}")
            with path.open("rb") as stream:
                files[path.relative_to(folder).as_posix()] = hashlib.file_digest(stream, "sha256").hexdigest()
    if not files:
        raise ValueError("Empty delivery")
    encoded = json.dumps(files, sort_keys=True, separators=(",", ":")).encode()
    digest = hashlib.sha256(encoded).hexdigest()
    matches = None if expected is None else digest == expected
    return {"allowed": matches is not False, "details": {"files": files, "digest": digest,
            "matches": matches, "behavior_verified": False, "review_status": "unverified"},
            "summary": "File identity only. Test the delivered copy and user operations separately."}


def verify_action(check, *, repo_path, text="", diff_file=None, contract_spec=None, completion_evidence=None,
                  delivery_dir=None, expected_digest=None):
    if check == "delivery":
        return delivery_identity(delivery_dir, expected_digest)
    if delivery_dir is not None or expected_digest is not None:
        raise ValueError("Delivery flags require --check delivery")
    if check == "yagni":
        return _verify_yagni(diff_file)
    if check == "contract-lock":
        return _verify_contract_lock(contract_spec)
    if check == "agent-notes":
        report = verify_agent_notes(repo_root=repo_path)
        return {"allowed": report["ok"], "details": report}
    if check == "release-gate":
        needed = release_review_requested(text)
        return {"allowed": needed, "details": {"needs_release_gate": needed},
                "summary": "Scope check only. This does not authorize deployment.",
                "recommended_next_step": f"Check revision and evidence for {repo_path}."}
    if check != "completion-evidence" or not completion_evidence:
        raise ValueError("Provide --completion-evidence for the requested check.")
    from jsonschema import ValidationError
    from verify_completion_evidence import evaluate_completion_evidence
    try:
        report = evaluate_completion_evidence(completion_evidence)
    except ValidationError as exc:
        return {"allowed": False, "error": exc.message}
    return {"allowed": report["completion_allowed"], "details": report}


def main():
    parser = argparse.ArgumentParser(description="Run one local check. Paths use the calling directory.")
    parser.add_argument("--check", required=True, choices=["delivery", "yagni", "contract-lock", "agent-notes",
                                                          "release-gate", "completion-evidence"])
    parser.add_argument("--repo", type=Path, default=Path.cwd(), dest="repo_path")
    parser.add_argument("--delivery-dir", type=Path)
    parser.add_argument("--expected-digest")
    parser.add_argument("--diff-file", type=Path)
    parser.add_argument("--contract-spec", type=Path)
    parser.add_argument("--completion-evidence", type=Path)
    parser.add_argument("--text", default="")
    parser.add_argument("--pretty", action="store_true")
    args = vars(parser.parse_args())
    pretty = args.pop("pretty")
    try:
        outcome = verify_action(**args)
    except (ValueError, OSError, RuntimeError) as exc:
        outcome = {"allowed": False, "error": str(exc)}
    print(json.dumps(outcome, indent=2 if pretty else None))
    return 0 if outcome["allowed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
