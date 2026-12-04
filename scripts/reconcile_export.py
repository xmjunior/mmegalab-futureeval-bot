"""Check unchanged prompts and IDs before scoring an Adaption JSONL export.

No repair, row dropping, network or model calls. Original files are never edited.
"""
import argparse
import hashlib
import json
from pathlib import Path

from evaluate import strict_json


def read_rows(path):
    raw = Path(path).read_bytes()
    rows = [strict_json(line) for line in raw.decode("utf-8").splitlines() if line.strip()]
    if not rows or not all(isinstance(row, dict) for row in rows):
        raise ValueError("empty_or_nonobject_jsonl")
    return rows, hashlib.sha256(raw).hexdigest()


def input_id(instruction):
    if not isinstance(instruction, str) or instruction.count("INPUT_JSON:\n") != 1:
        raise ValueError("missing_or_ambiguous_input_marker")
    item = strict_json(instruction.split("INPUT_JSON:\n", 1)[1])
    if not isinstance(item, dict) or set(item) != {"id", "language", "title"}:
        raise ValueError("invalid_input_fields")
    if not isinstance(item["id"], str) or not item["id"].strip():
        raise ValueError("invalid_input_id")
    return item["id"]


def reconcile(original_path, candidate_path, prompt_key="instruction", response_key="response"):
    original, original_sha = read_rows(original_path)
    candidate, candidate_sha = read_rows(candidate_path)
    prompts = {}
    for row in original:
        key = input_id(row["instruction"])
        if key in prompts:
            raise ValueError("duplicate_original_id")
        prompts[key] = row["instruction"]
    errors, seen, normalized = [], set(), []
    for line, row in enumerate(candidate, 1):
        try:
            prompt = row[prompt_key]
            response = row[response_key]
            key = input_id(prompt)
            if key not in prompts:
                raise ValueError("unexpected_id")
            if key in seen:
                raise ValueError("duplicate_candidate_id")
            seen.add(key)
            if prompt != prompts[key]:
                raise ValueError("instruction_changed")
            if not isinstance(response, str):
                raise ValueError("response_not_string")
            parsed = strict_json(response)
            if not isinstance(parsed, dict) or parsed.get("id") != key:
                raise ValueError("response_id_mismatch")
            normalized.append({"instruction": prompt, "response": response})
        except (KeyError, ValueError, TypeError) as exc:
            errors.append({"line": line, "reason": str(exc)})
    missing = sorted(set(prompts) - seen)
    if missing:
        errors.append({"reason": "missing_ids", "ids": missing})
    valid = not errors and len(normalized) == len(original)
    report = {"reconciliation_valid": valid, "expected_rows": len(original),
              "export_rows": len(candidate), "matched_unchanged_prompts": len(normalized),
              "original_sha256": original_sha, "export_sha256": candidate_sha,
              "column_mapping": {"instruction": prompt_key, "response": response_key},
              "errors": errors,
              "limitation": "Input identity only; output schema and semantic accuracy require evaluate.py."}
    return report, normalized if valid else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--original", required=True, type=Path)
    parser.add_argument("--candidate", required=True, type=Path)
    parser.add_argument("--prompt-key", default="instruction")
    parser.add_argument("--response-key", default="response")
    parser.add_argument("--normalized-output", type=Path)
    args = parser.parse_args()
    if args.normalized_output and args.normalized_output.exists():
        parser.error("normalized output already exists; preserve it and choose a new explicit path")
    try:
        report, normalized = reconcile(args.original, args.candidate, args.prompt_key, args.response_key)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError) as exc:
        report, normalized = {"reconciliation_valid": False, "errors": [{"reason": str(exc)}]}, None
    if normalized is not None and args.normalized_output:
        with args.normalized_output.open("x", encoding="utf-8", newline="\n") as out:
            for row in normalized:
                out.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return 0 if report["reconciliation_valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
