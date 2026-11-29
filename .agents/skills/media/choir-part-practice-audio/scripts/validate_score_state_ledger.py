from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


STATE_FIELDS = ("clef", "key_signature", "meter")


def fail(errors: list[str], message: str) -> None:
    errors.append(message)


def evidence_present(value) -> bool:
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, list):
        return bool(value) and all(isinstance(item, str) and item.strip() for item in value)
    return False


def validate_state(record: dict, where: str, errors: list[str]) -> None:
    if not isinstance(record.get("clef"), str) or not record["clef"].strip():
        fail(errors, f"{where}: clef must be a nonempty string")
    key = record.get("key_signature")
    if not isinstance(key, list) or not all(isinstance(item, str) and item.strip() for item in key):
        fail(errors, f"{where}: key_signature must be a list of accidental names; use [] for none")
    elif len(key) != len(set(key)):
        fail(errors, f"{where}: key_signature contains duplicate accidentals")
    if not isinstance(record.get("meter"), str) or not record["meter"].strip():
        fail(errors, f"{where}: meter must be a nonempty string")
    if not evidence_present(record.get("evidence")):
        fail(errors, f"{where}: evidence must be a nonempty string or list of strings")


def require_int(record: dict, key: str, where: str, errors: list[str]) -> int | None:
    value = record.get(key)
    if not isinstance(value, int) or isinstance(value, bool):
        fail(errors, f"{where}: {key} must be an integer")
        return None
    return value


def canonical_span(span: dict) -> dict:
    return {key: span.get(key) for key in ("start_measure", "end_measure", *STATE_FIELDS)}


def active_span(spans: list[dict], measure: int) -> dict | None:
    return next((span for span in spans if span["start_measure"] <= measure <= span["end_measure"]), None)


def validate(ledger: dict, score: dict | None = None) -> list[str]:
    errors: list[str] = []
    measure_count = ledger.get("measure_count")
    if not isinstance(measure_count, int) or isinstance(measure_count, bool) or measure_count < 1:
        fail(errors, "measure_count must be a positive integer")
        return errors

    systems = ledger.get("systems")
    if not isinstance(systems, list) or not systems:
        fail(errors, "systems must be a nonempty list")
        systems = []
    expected_start = 1
    previous_system = 0
    for index, system in enumerate(systems):
        where = f"systems[{index}]"
        if not isinstance(system, dict):
            fail(errors, f"{where}: must be an object")
            continue
        system_no = require_int(system, "system", where, errors)
        page = require_int(system, "page", where, errors)
        start = require_int(system, "start_measure", where, errors)
        end = require_int(system, "end_measure", where, errors)
        validate_state(system, where, errors)
        if system_no is not None and system_no <= previous_system:
            fail(errors, f"{where}: system numbers must be strictly increasing")
        if system_no is not None:
            previous_system = system_no
        if page is not None and page < 1:
            fail(errors, f"{where}: page must be at least 1")
        if start is not None and end is not None:
            if start != expected_start:
                fail(errors, f"{where}: expected start_measure {expected_start}, got {start}")
            if end < start:
                fail(errors, f"{where}: end_measure precedes start_measure")
            expected_start = end + 1
    if systems and expected_start != measure_count + 1:
        fail(errors, f"systems end at measure {expected_start - 1}, expected {measure_count}")

    spans = ledger.get("state_spans")
    if not isinstance(spans, list) or not spans:
        fail(errors, "state_spans must be a nonempty list")
        spans = []
    expected_start = 1
    clean_spans: list[dict] = []
    for index, span in enumerate(spans):
        where = f"state_spans[{index}]"
        if not isinstance(span, dict):
            fail(errors, f"{where}: must be an object")
            continue
        start = require_int(span, "start_measure", where, errors)
        end = require_int(span, "end_measure", where, errors)
        validate_state(span, where, errors)
        if start is not None and end is not None:
            if start != expected_start:
                fail(errors, f"{where}: expected start_measure {expected_start}, got {start}")
            if end < start:
                fail(errors, f"{where}: end_measure precedes start_measure")
            expected_start = end + 1
            clean_spans.append(span)
    if spans and expected_start != measure_count + 1:
        fail(errors, f"state_spans end at measure {expected_start - 1}, expected {measure_count}")

    change_points = ledger.get("change_points", [])
    if not isinstance(change_points, list):
        fail(errors, "change_points must be a list")
        change_points = []
    change_map: dict[int, set[str]] = {}
    for index, point in enumerate(change_points):
        where = f"change_points[{index}]"
        if not isinstance(point, dict):
            fail(errors, f"{where}: must be an object")
            continue
        measure = require_int(point, "measure", where, errors)
        categories = point.get("categories")
        if not isinstance(categories, list) or not categories or not all(item in STATE_FIELDS for item in categories):
            fail(errors, f"{where}: categories must contain clef, key_signature, and/or meter")
            categories = []
        if not evidence_present(point.get("evidence")):
            fail(errors, f"{where}: evidence must be nonempty")
        if measure is not None:
            change_map.setdefault(measure, set()).update(categories)

    for previous, current in zip(clean_spans, clean_spans[1:]):
        changed = {field for field in STATE_FIELDS if previous.get(field) != current.get(field)}
        boundary = current["start_measure"]
        if not changed:
            fail(errors, f"state span beginning at measure {boundary} repeats the preceding state; merge the spans")
        missing = changed - change_map.get(boundary, set())
        if missing:
            fail(errors, f"measure {boundary}: change_points missing categories {sorted(missing)}")

    for index, system in enumerate(systems):
        if not isinstance(system, dict) or not isinstance(system.get("start_measure"), int):
            continue
        span = active_span(clean_spans, system["start_measure"])
        if span is None:
            fail(errors, f"systems[{index}]: no active state span at measure {system['start_measure']}")
            continue
        for field in STATE_FIELDS:
            if system.get(field) != span.get(field):
                fail(errors, f"systems[{index}] measure {system['start_measure']}: {field} disagrees with active state span")

    if score is not None:
        measures = score.get("measures")
        if not isinstance(measures, list) or len(measures) != measure_count:
            fail(errors, f"score measures length must equal ledger measure_count {measure_count}")
        score_spans = score.get("state_spans")
        if not isinstance(score_spans, list):
            fail(errors, "score must embed validated state_spans")
        elif [canonical_span(x) for x in score_spans] != [canonical_span(x) for x in clean_spans]:
            fail(errors, "score state_spans do not match the validated ledger")

    return errors


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate a score's clef/key/meter state ledger.")
    parser.add_argument("ledger", type=Path)
    parser.add_argument("--score", type=Path, help="Optional transcription JSON that must embed matching state_spans")
    args = parser.parse_args()
    ledger = json.loads(args.ledger.read_text(encoding="utf-8"))
    score = json.loads(args.score.read_text(encoding="utf-8")) if args.score else None
    errors = validate(ledger, score)
    if errors:
        print(json.dumps({"valid": False, "errors": errors}, ensure_ascii=False, indent=2))
        sys.exit(1)
    print(json.dumps({"valid": True, "measure_count": ledger["measure_count"], "systems": len(ledger["systems"]), "state_spans": len(ledger["state_spans"])}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
