from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path


def is_sounding(measure: dict) -> bool:
    return any(any(p not in {None, "rest"} for p in event.get("notes", [event.get("note")]))
               for event in measure["events"])


def any_branch(value) -> bool:
    if isinstance(value, list):
        return any(bool(item) for item in value)
    if isinstance(value, dict):
        return any(bool(item) for item in value.values())
    return bool(value)


def complexity(measure: dict, previous: dict | None) -> int:
    score = 0
    for event in measure["events"]:
        pitch_text = " ".join(event.get("notes", [event.get("note", "")]))
        score += 3 * int("notes" in event)
        score += 2 * int("#" in pitch_text or "b" in pitch_text)
        score += 2 * int(any_branch(event.get("tie_to_next")) or any_branch(event.get("tie_from_prev")))
        score += 2 * int(any_branch(event.get("slur_to_next")) or any_branch(event.get("slur_from_prev")))
        score += int(event.get("unpitched", False))
    if measure.get("tempo_end_bpm") is not None:
        score += 3
    if previous:
        score += 2 * int(measure.get("time_signature") != previous.get("time_signature"))
        score += 2 * int(measure.get("key_signature") != previous.get("key_signature"))
        score += int(measure.get("tempo_bpm") != previous.get("tempo_bpm"))
    return score


def state_change_indices(score: dict) -> list[int]:
    """Return measure indices where a validated clef/key/meter span begins."""
    by_number = {measure["number"]: index for index, measure in enumerate(score["measures"])}
    result = []
    for span in score.get("state_spans", [])[1:]:
        index = by_number.get(span.get("start_measure"))
        if index is not None and index not in result:
            result.append(index)
    return result


def selection_plan(score: dict, round_number: int, replace_complexity=None) -> dict:
    if round_number < 1:
        raise ValueError("round must be positive")
    measures = [dict(m, number=m.get("number", i)) if isinstance(m, dict)
                else {"number": i, "events": m}
                for i, m in enumerate(score["measures"], 1)]
    score = dict(score, measures=measures)
    if len(measures) <= 5:
        return {"round": round_number, "measures": [m["number"] for m in measures],
                "selection": [{"measure": m["number"], "reasons": ["all_measures"]} for m in measures]}

    sounding = [i for i, measure in enumerate(measures) if is_sounding(measure)]
    pool = sounding if len(sounding) >= 5 else list(range(len(measures)))
    selected: dict[int, list[str]] = {}

    def add(index: int, reason: str) -> None:
        selected.setdefault(index, []).append(reason)

    add(pool[0], "first_sounding")
    add(pool[-1], "last_sounding")
    add(min(pool, key=lambda i: abs(i - (len(measures) - 1) / 2)), "middle")

    # Reserve one of the five slots for an actual clef/key/meter boundary.
    # This prevents a deterministic random sample from missing a consequential
    # state change that affects every following pitch or duration.
    changes = [index for index in state_change_indices(score) if index in pool]
    if changes:
        add(changes[0], "state_change")

    ranked = sorted(
        pool,
        key=lambda i: (complexity(measures[i], measures[i - 1] if i else None), -i),
        reverse=True,
    )
    complex_index = next(i for i in ranked if i not in selected)
    add(complex_index, "complexity")

    # Only musical fields affect the seed. Titles, file paths, prose evidence
    # and audit annotations cannot reshuffle an already chosen sample.
    event_keys = ("note", "notes", "beats", "duration", "tie", "slur", "tie_to_next",
                  "tie_from_prev", "slur_to_next", "slur_from_prev", "fermata",
                  "fermata_factor", "staccato", "unpitched")
    measure_keys = ("number", "time_signature", "key_signature", "tempo_bpm",
                    "tempo_end_bpm", "allow_incomplete")
    musical = {k: score[k] for k in ("tempo_bpm", "time_signature", "key_signature",
                                   "performance_order", "fermata_factor") if k in score}
    musical["state_spans"] = [{k: span[k] for k in ("start_measure", "end_measure", "clef",
                              "key_signature", "meter") if k in span}
                             for span in score.get("state_spans", [])]
    musical["measures"] = [
        dict({k: m[k] for k in measure_keys if k in m},
             events=[{k: e[k] for k in event_keys if k in e} for e in m["events"]])
        for m in measures
    ]
    canonical = json.dumps(musical, ensure_ascii=False, sort_keys=True).encode("utf-8")
    digest = hashlib.sha256(canonical + f"|round={round_number}".encode()).digest()
    rng = random.Random(int.from_bytes(digest, "big"))
    remaining = [i for i in pool if i not in selected]
    rng.shuffle(remaining)
    for index in remaining:
        if len(selected) >= 5:
            break
        add(index, "random")

    if len(selected) < 5:
        for index in range(len(measures)):
            add(index, "coverage")
            if len(selected) >= 5:
                break
    replacement = None
    if replace_complexity is not None:
        target = next((i for i, m in enumerate(measures)
                       if str(m["number"]) == str(replace_complexity)), None)
        if target is None:
            raise ValueError("Replacement measure does not exist")
        if target not in selected:
            replacement = {"from": measures[complex_index]["number"], "to": measures[target]["number"]}
            del selected[complex_index]
            add(target, "complexity_override")
    plan = {"round": round_number, "measures": [measures[i]["number"] for i in sorted(selected)],
            "selection": [{"measure": measures[i]["number"], "reasons": selected[i]}
                          for i in sorted(selected)]}
    if replacement:
        plan["replacement"] = replacement
    return plan


def choose(score: dict, round_number: int) -> list[int | str]:
    return selection_plan(score, round_number)["measures"]


def main() -> None:
    parser = argparse.ArgumentParser(description="Select a reproducible five-measure delivery-check sample.")
    parser.add_argument("json_path", type=Path)
    parser.add_argument("--round", type=int, default=1, dest="round_number")
    parser.add_argument("--replace-complexity", help="Source-identified consequential measure")
    parser.add_argument("--output", type=Path, help="Save the chosen sample and its reasons before checking WAV")
    args = parser.parse_args()
    if args.round_number < 1:
        raise ValueError("--round must be at least 1")
    score = json.loads(args.json_path.read_text(encoding="utf-8-sig"))
    result = json.dumps(selection_plan(score, args.round_number, args.replace_complexity),
                        ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(result+"\n", encoding="utf-8")
    print(result)


if __name__ == "__main__":
    main()
