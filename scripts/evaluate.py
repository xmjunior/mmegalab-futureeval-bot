#!/usr/bin/env python3
"""Score supplied local labels; no inference, network, or platform evaluation.

Prediction files may contain strict response objects or Adaption export rows
with string ``instruction`` and a string ``response`` containing that object.
Invalid/missing/duplicate predictions count as errors against the full gold
denominator. Structurally invalid comparisons exit 2, even if some scores are
100%. A valid comparison exits 0 regardless of its accuracy.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from typing import Any


FAMILIES = frozenset({
    "FINANCE", "HR", "SALES", "MARKETING", "OPERATIONS", "TECH_DATA",
    "ENGINEERING", "LOGISTICS_PROCUREMENT", "LEGAL_COMPLIANCE",
    "GENERAL_MANAGEMENT", "CUSTOMER_SERVICE", "OTHER", "UNKNOWN",
})
LEVELS = frozenset({
    "INTERN", "JUNIOR", "PROFESSIONAL", "SENIOR", "SUPERVISOR",
    "MANAGER", "DIRECTOR", "EXECUTIVE", "UNKNOWN",
})
MANAGEMENT = frozenset({"SUPERVISOR", "MANAGER", "DIRECTOR", "EXECUTIVE"})
NON_MANAGEMENT = frozenset({"INTERN", "JUNIOR", "PROFESSIONAL", "SENIOR"})
RESPONSE_KEYS = frozenset({"id", "family", "level", "insufficient_evidence"})
LANGUAGES = frozenset({"es", "pt-BR"})


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_json_key:" + key)
        result[key] = value
    return result


def _reject_constant(value: str) -> Any:
    raise ValueError("non_finite_json_number:" + value)


def _finite_float(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("non_finite_json_number:" + value)
    return number


def strict_json(text: str) -> Any:
    return json.loads(
        text, object_pairs_hook=_unique_object,
        parse_constant=_reject_constant, parse_float=_finite_float,
    )


def _valid_id(value: Any) -> bool:
    return isinstance(value, str) and bool(value) and value == value.strip()


def response_errors(row: Any, *, exact_keys: bool = True) -> list[str]:
    if not isinstance(row, dict):
        return ["response_not_object"]
    errors = []
    if exact_keys and set(row) != RESPONSE_KEYS:
        errors.append("response_keys_must_be_exact")
    elif not RESPONSE_KEYS.issubset(row):
        errors.append("missing_required_response_keys")
    if not _valid_id(row.get("id")):
        errors.append("invalid_id")
    if not isinstance(row.get("family"), str) or row["family"] not in FAMILIES:
        errors.append("invalid_family")
    if not isinstance(row.get("level"), str) or row["level"] not in LEVELS:
        errors.append("invalid_level")
    if type(row.get("insufficient_evidence")) is not bool:
        errors.append("insufficient_evidence_must_be_boolean")
    elif row["insufficient_evidence"] != (
        row.get("family") == "UNKNOWN" or row.get("level") == "UNKNOWN"
    ):
        errors.append("insufficient_evidence_must_match_unknown_fields")
    return errors


def _read_jsonl(path: Path, kind: str) -> tuple[list[dict], dict, list[dict]]:
    info: dict[str, Any] = {"path": str(path), "sha256": None, "rows": 0}
    errors = []
    try:
        raw = path.read_bytes()
        info["sha256"] = hashlib.sha256(raw).hexdigest()
        content = raw.decode("utf-8")
    except (OSError, UnicodeError) as exc:
        errors.append({"source": kind, "reason": "file_unreadable", "detail": str(exc)})
        return [], info, errors
    rows = []
    for line_number, line in enumerate(content.splitlines(), 1):
        if not line.strip():
            continue
        info["rows"] += 1
        try:
            value = strict_json(line)
            rows.append({"line": line_number, "value": value})
        except (ValueError, TypeError) as exc:
            errors.append({
                "source": kind, "line": line_number,
                "reason": "invalid_json", "detail": str(exc),
            })
    return rows, info, errors


def _rate(count: int, denominator: int) -> dict[str, Any]:
    return {
        "count": count, "denominator": denominator,
        "rate": count / denominator if denominator else None,
    }


def _summarize(details: list[dict]) -> dict:
    total = len(details)
    available = [d for d in details if d["status"] == "valid"]
    metrics: dict[str, Any] = {
        "expected_rows": total,
        "schema_validity": _rate(len(available), total),
        "exact_family": _rate(sum(d["family_correct"] for d in details), total),
        "exact_level": _rate(sum(d["level_correct"] for d in details), total),
        "exact_joint": _rate(sum(d["joint_correct"] for d in details), total),
    }
    abstention = {}
    for field in ("family", "level"):
        unknown_gold = [d for d in details if d["expected"][field] == "UNKNOWN"]
        known_gold = [d for d in details if d["expected"][field] != "UNKNOWN"]
        unknown_available = [d for d in unknown_gold if d["status"] == "valid"]
        known_available = [d for d in known_gold if d["status"] == "valid"]
        abstention[field] = {
            "gold_unknown": len(unknown_gold),
            "gold_known": len(known_gold),
            "correct_abstention": _rate(
                sum(d["predicted"][field] == "UNKNOWN" for d in unknown_available),
                len(unknown_gold),
            ),
            "incorrect_abstention": _rate(
                sum(d["predicted"][field] == "UNKNOWN" for d in known_available),
                len(known_gold),
            ),
            "under_abstention": _rate(
                sum(d["predicted"][field] != "UNKNOWN" for d in unknown_available),
                len(unknown_gold),
            ),
            "missing_or_invalid_on_gold_unknown": len(unknown_gold) - len(unknown_available),
            "missing_or_invalid_on_gold_known": len(known_gold) - len(known_available),
        }
    metrics["abstention"] = abstention
    known_gold = [d for d in details if d["expected"]["level"] != "UNKNOWN"]
    comparable = [
        d for d in known_gold
        if d["status"] == "valid" and d["predicted"]["level"] != "UNKNOWN"
    ]
    management_as_non = sum(
        d["expected"]["level"] in MANAGEMENT
        and d["predicted"]["level"] in NON_MANAGEMENT for d in comparable
    )
    non_as_management = sum(
        d["expected"]["level"] in NON_MANAGEMENT
        and d["predicted"]["level"] in MANAGEMENT for d in comparable
    )
    metrics["severe_level_mismatch"] = {
        "definition": "crossing explicit management and non-management buckets; UNKNOWN is separate",
        "management_labels": sorted(MANAGEMENT),
        "non_management_labels": sorted(NON_MANAGEMENT),
        "observed_cross_bucket_mismatch": _rate(management_as_non + non_as_management, len(comparable)),
        "management_as_non_management": management_as_non,
        "non_management_as_management": non_as_management,
        "expected_known_gold": len(known_gold),
        "gold_unknown_excluded": total - len(known_gold),
        "predicted_unknown_on_known_gold": sum(
            d["status"] == "valid" and d["predicted"]["level"] == "UNKNOWN" for d in known_gold
        ),
        "missing_or_invalid_on_known_gold": sum(d["status"] != "valid" for d in known_gold),
    }
    return metrics


def evaluate(reference_path: str | Path, predictions_path: str | Path) -> tuple[dict, int]:
    reference_rows, reference_info, reference_errors = _read_jsonl(Path(reference_path), "reference")
    prediction_rows, prediction_info, prediction_errors = _read_jsonl(Path(predictions_path), "predictions")
    errors = reference_errors + prediction_errors
    reference: dict[str, dict] = {}
    ref_lines: dict[str, int] = {}
    for entry in reference_rows:
        row, line = entry["value"], entry["line"]
        reasons = response_errors(row, exact_keys=False)
        if isinstance(row, dict):
            if not isinstance(row.get("language"), str) or row["language"] not in LANGUAGES:
                reasons.append("invalid_language")
            if not isinstance(row.get("title"), str) or not row["title"].strip():
                reasons.append("invalid_title")
            row_id = row.get("id")
        else:
            row_id = None
        if reasons:
            errors.append({"source": "reference", "line": line, "id": row_id, "reason": "invalid_reference", "details": reasons})
        if _valid_id(row_id):
            if row_id in ref_lines:
                errors.append({"source": "reference", "line": line, "id": row_id, "reason": "duplicate_id", "first_line": ref_lines[row_id]})
            else:
                ref_lines[row_id] = line
                if not reasons:
                    reference[row_id] = row
    if reference_info["rows"] == 0 and not reference_errors:
        errors.append({"source": "reference", "reason": "empty_reference"})

    by_id: dict[str, list[dict]] = {}
    schema_valid_rows = 0
    for entry in prediction_rows:
        row, line = entry["value"], entry["line"]
        reasons = []
        if isinstance(row, dict) and "response" in row:
            if not isinstance(row.get("instruction"), str) or not row["instruction"].strip():
                reasons.append("export_instruction_must_be_nonempty_string")
            if not isinstance(row["response"], str):
                reasons.append("export_response_must_be_json_string")
                row = None
            else:
                try:
                    row = strict_json(row["response"])
                except (ValueError, TypeError) as exc:
                    reasons.append("invalid_response_json:" + str(exc))
                    row = None
        reasons.extend(response_errors(row))
        row_id = row.get("id") if isinstance(row, dict) else None
        if not reasons:
            schema_valid_rows += 1
        else:
            errors.append({"source": "predictions", "line": line, "id": row_id, "reason": "invalid_prediction", "details": reasons})
        if _valid_id(row_id):
            by_id.setdefault(row_id, []).append({"row": row, "line": line, "reasons": reasons})

    for row_id, entries in by_id.items():
        if len(entries) > 1:
            errors.append({"source": "predictions", "id": row_id, "reason": "duplicate_id", "lines": [e["line"] for e in entries]})
        if row_id not in ref_lines:
            errors.append({"source": "predictions", "id": row_id, "reason": "unexpected_id", "lines": [e["line"] for e in entries]})

    details = []
    reference_valid = not any(e["source"] == "reference" for e in errors)
    if reference_valid:
        for row_id, gold in reference.items():
            entries = by_id.get(row_id, [])
            predicted = None
            if not entries:
                status, reasons = "missing", ["missing_prediction"]
                errors.append({"source": "predictions", "id": row_id, "reason": "missing_prediction"})
            elif len(entries) > 1:
                status, reasons = "duplicate", ["duplicate_prediction_id"]
            elif entries[0]["reasons"]:
                status, reasons = "invalid", entries[0]["reasons"]
            else:
                status, reasons = "valid", []
                predicted = entries[0]["row"]
            family_correct = predicted is not None and predicted["family"] == gold["family"]
            level_correct = predicted is not None and predicted["level"] == gold["level"]
            joint_correct = bool(family_correct and level_correct and predicted["insufficient_evidence"] == gold["insufficient_evidence"])
            details.append({
                "id": row_id, "language": gold["language"], "status": status,
                "reasons": reasons, "prediction_lines": [e["line"] for e in entries],
                "expected": {k: gold[k] for k in sorted(RESPONSE_KEYS)},
                "predicted": predicted,
                "family_correct": bool(family_correct), "level_correct": bool(level_correct),
                "joint_correct": joint_correct,
            })
    report = {
        "format_version": "1.0",
        "evaluation_kind": "local_supplied_labels_only",
        "comparison_valid": not errors,
        "reference_valid": reference_valid,
        "inputs": {"reference": reference_info, "predictions": prediction_info},
        "expected_rows": reference_info["rows"],
        "expected_unique_ids": len(ref_lines),
        "prediction_file_schema_validity": _rate(schema_valid_rows, prediction_info["rows"]),
        "metrics": _summarize(details) if reference_valid else None,
        "by_language": {
            lang: _summarize([d for d in details if d["language"] == lang])
            for lang in sorted(LANGUAGES)
        } if reference_valid else None,
        "errors": errors,
        "details": details,
        "limitations": [
            "This local evaluator makes no model, provider or native Adaption evaluation calls; it scores supplied files whose upstream provenance is recorded separately.",
            "Invalid reference data suppresses scores because the gold denominator is not trustworthy.",
            "All expected IDs remain in accuracy denominators when predictions are missing, duplicate or invalid.",
            "Unexpected rows and file errors invalidate the comparison even when expected-ID scores are high.",
        ],
    }
    return report, 0 if report["comparison_valid"] else 2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", required=True, type=Path)
    parser.add_argument("--predictions", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    if args.output and args.output.resolve() in {args.reference.resolve(), args.predictions.resolve()}:
        parser.error("--output must not overwrite either input file")
    report, code = evaluate(args.reference, args.predictions)
    serialized = json.dumps(report, ensure_ascii=True, indent=2, allow_nan=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(serialized, encoding="utf-8")
    else:
        print(serialized, end="")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
