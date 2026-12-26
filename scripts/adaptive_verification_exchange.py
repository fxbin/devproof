# [INPUT]: 仓库 scripts/adaptive_verification_exchange.py 的标准库实现。
# [OUTPUT]: 验证和转换 AV v1 数据。
# [POS]: 独立包副本。主仓测试核对正文与源文件一致。
# [PROTOCOL]: Update this header on change, then check AGENTS.md
"""Import-safe stdlib validation and adaptation for AV exchange v1."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime
from typing import Any, Mapping
import re

SUPPORTED_MAJOR = 1
TAXONOMY = {"coverage", "correctness", "adversarial"}
RISKS = {"low", "medium", "high", "critical"}
STATUSES = {"open", "accepted", "rejected", "needs_work", "advisory"}
SEMVER = re.compile(r"\d+\.\d+\.\d+")


class ExchangeValidationError(ValueError):
    pass


def _major(value: Any, field: str) -> int:
    if not isinstance(value, str) or not SEMVER.fullmatch(value):
        raise ExchangeValidationError(f"{field} must be semantic version")
    return int(value.split(".", 1)[0])


def _require(obj: Mapping[str, Any], fields: set[str], where: str, optional: set[str] | None = None) -> None:
    missing = fields - set(obj)
    if missing:
        raise ExchangeValidationError(f"{where} missing: {', '.join(sorted(missing))}")
    unknown = set(obj) - fields - (optional or set())
    if unknown:
        raise ExchangeValidationError(f"{where} unknown: {', '.join(sorted(unknown))}")


def _string(value: Any, field: str, *, nonempty: bool = True) -> None:
    if not isinstance(value, str) or (nonempty and not value):
        qualifier = "non-empty " if nonempty else ""
        raise ExchangeValidationError(f"{field} must be a {qualifier}string")


def _string_array(value: Any, field: str, *, unique: bool = False) -> None:
    if not isinstance(value, list) or not all(isinstance(item, str) and item for item in value):
        raise ExchangeValidationError(f"{field} must be an array of non-empty strings")
    if unique and len(value) != len(set(value)):
        raise ExchangeValidationError(f"{field} must contain unique values")


def _datetime(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T.+(?:Z|[+-]\d{2}:\d{2})", value):
        raise ExchangeValidationError(f"{field} must be an RFC3339 date-time with timezone")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ExchangeValidationError(f"{field} must be an RFC3339 date-time with timezone") from exc
    if parsed.tzinfo is None:
        raise ExchangeValidationError(f"{field} must include timezone")
    return parsed


def validate_exchange(envelope: Mapping[str, Any]) -> dict[str, Any]:
    """Validate v1 shape, enums, references, and ordering; return a deep copy."""
    if not isinstance(envelope, Mapping):
        raise ExchangeValidationError("envelope must be an object")
    required = {"protocol_version", "schema_version", "producer", "consumer", "identity", "risk", "budget", "verification", "evidence", "findings", "disposition", "timestamps", "correlation_id", "extensions"}
    _require(envelope, required, "envelope")
    for field in ("protocol_version", "schema_version"):
        if _major(envelope[field], field) != SUPPORTED_MAJOR:
            raise ExchangeValidationError(f"unsupported {field} major (fail closed)")

    for field in ("producer", "consumer"):
        value = envelope[field]
        if not isinstance(value, Mapping):
            raise ExchangeValidationError(f"{field} must be object")
        _require(value, {"skill"}, field, {"instance"})
        _string(value["skill"], f"{field}.skill")
        if "instance" in value:
            _string(value["instance"], f"{field}.instance", nonempty=False)

    identity = envelope["identity"]
    if not isinstance(identity, Mapping):
        raise ExchangeValidationError("identity must be object")
    _require(identity, {"artifact_id", "task_id"}, "identity")
    for field in ("artifact_id", "task_id"):
        _string(identity[field], f"identity.{field}")

    risk = envelope["risk"]
    if not isinstance(risk, Mapping):
        raise ExchangeValidationError("risk must be object")
    _require(risk, {"level"}, "risk", {"reasons"})
    if risk["level"] not in RISKS:
        raise ExchangeValidationError("invalid risk.level")
    if "reasons" in risk and (not isinstance(risk["reasons"], list) or not all(isinstance(item, str) for item in risk["reasons"])):
        raise ExchangeValidationError("risk.reasons must be an array of strings")

    budget = envelope["budget"]
    if not isinstance(budget, Mapping):
        raise ExchangeValidationError("budget must be object")
    limits = {"reviewer_limit", "retry_limit", "objective_checks_limit"}
    _require(budget, {"level"}, "budget", limits)
    if budget["level"] not in RISKS:
        raise ExchangeValidationError("invalid budget.level")
    for key in limits:
        if key in budget and (not isinstance(budget[key], int) or isinstance(budget[key], bool) or budget[key] < 0):
            raise ExchangeValidationError(f"invalid budget.{key}")

    verification = envelope["verification"]
    if not isinstance(verification, Mapping):
        raise ExchangeValidationError("verification must be object")
    _require(verification, {"independence", "provenance"}, "verification")
    if verification["independence"] not in {"independent", "logical_only", "self_review", "unknown"}:
        raise ExchangeValidationError("invalid verification.independence")
    provenance = verification["provenance"]
    if not isinstance(provenance, list):
        raise ExchangeValidationError("verification.provenance must be array")
    provenance_ids: set[str] = set()
    for index, item in enumerate(provenance):
        where = f"verification.provenance[{index}]"
        if not isinstance(item, Mapping):
            raise ExchangeValidationError(f"{where} must be object")
        _require(item, {"id", "kind"}, where, {"ref"})
        _string(item["id"], f"{where}.id")
        if item["id"] in provenance_ids:
            raise ExchangeValidationError("duplicate provenance id")
        provenance_ids.add(item["id"])
        if item["kind"] not in {"agent", "human", "tool", "process"}:
            raise ExchangeValidationError(f"{where}.kind invalid enum")
        if "ref" in item:
            _string(item["ref"], f"{where}.ref", nonempty=False)

    evidence = envelope["evidence"]
    findings = envelope["findings"]
    if not isinstance(evidence, list) or not isinstance(findings, list):
        raise ExchangeValidationError("evidence/findings must be arrays")
    evidence_ids: set[str] = set()
    for index, item in enumerate(evidence):
        where = f"evidence[{index}]"
        if not isinstance(item, Mapping):
            raise ExchangeValidationError(f"{where} must be object")
        _require(item, {"id", "kind", "ref"}, where, {"digest"})
        _string(item["id"], f"{where}.id")
        _string(item["ref"], f"{where}.ref")
        if item["kind"] not in {"objective_check", "source", "artifact", "observation", "decision"}:
            raise ExchangeValidationError(f"{where}.kind invalid enum")
        if "digest" in item:
            _string(item["digest"], f"{where}.digest", nonempty=False)
        if item["id"] in evidence_ids:
            raise ExchangeValidationError("duplicate evidence id")
        evidence_ids.add(item["id"])

    finding_ids: set[str] = set()
    unresolved_by_state: set[str] = set()
    for index, item in enumerate(findings):
        where = f"findings[{index}]"
        if not isinstance(item, Mapping):
            raise ExchangeValidationError(f"{where} must be object")
        _require(item, {"id", "taxonomy", "severity", "summary", "evidence_refs", "disposition"}, where)
        _string(item["id"], f"{where}.id")
        _string(item["summary"], f"{where}.summary")
        if item["id"] in finding_ids:
            raise ExchangeValidationError("duplicate finding id")
        finding_ids.add(item["id"])
        if item["taxonomy"] not in TAXONOMY or item["severity"] not in {"info", "low", "medium", "high", "critical"}:
            raise ExchangeValidationError("invalid finding enum")
        if item["disposition"] not in {"open", "accepted", "rejected", "resolved", "deferred"}:
            raise ExchangeValidationError("invalid finding disposition")
        _string_array(item["evidence_refs"], f"{where}.evidence_refs", unique=True)
        if not set(item["evidence_refs"]).issubset(evidence_ids):
            raise ExchangeValidationError("dangling evidence reference")
        if item["disposition"] != "resolved":
            unresolved_by_state.add(item["id"])

    disposition = envelope["disposition"]
    if not isinstance(disposition, Mapping):
        raise ExchangeValidationError("disposition must be object")
    _require(disposition, {"status", "closure_owner", "unresolved_finding_ids"}, "disposition")
    if disposition["status"] not in STATUSES:
        raise ExchangeValidationError("invalid disposition.status")
    _string(disposition["closure_owner"], "disposition.closure_owner")
    unresolved = disposition["unresolved_finding_ids"]
    _string_array(unresolved, "disposition.unresolved_finding_ids", unique=True)
    if set(unresolved) != unresolved_by_state:
        raise ExchangeValidationError("disposition.unresolved_finding_ids must exactly match all unresolved findings")

    timestamps = envelope["timestamps"]
    if not isinstance(timestamps, Mapping):
        raise ExchangeValidationError("timestamps must be object")
    _require(timestamps, {"created_at", "updated_at"}, "timestamps")
    created = _datetime(timestamps["created_at"], "timestamps.created_at")
    updated = _datetime(timestamps["updated_at"], "timestamps.updated_at")
    if updated < created:
        raise ExchangeValidationError("timestamps.updated_at precedes created_at")
    _string(envelope["correlation_id"], "correlation_id")
    if not isinstance(envelope["extensions"], Mapping):
        raise ExchangeValidationError("extensions must be object")
    return deepcopy(dict(envelope))


def adapt_exchange(envelope: Mapping[str, Any], *, consumer_skill: str | None = None) -> dict[str, Any]:
    """Return a validated copy, preserving extensions and closure ownership."""
    result = validate_exchange(envelope)
    if consumer_skill is not None:
        _string(consumer_skill, "consumer_skill")
        result["consumer"] = {**result["consumer"], "skill": consumer_skill}
    return result
