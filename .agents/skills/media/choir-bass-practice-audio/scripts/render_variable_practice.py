from __future__ import annotations

import argparse
import json
import math
import re
import struct
import wave
from pathlib import Path

import numpy as np


SAMPLE_RATE = 44_100
TICKS_PER_QUARTER = 480
NOTE_BASE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
DURATIONS = {"whole": 4, "half": 2, "quarter": 1, "eighth": .5,
             "sixteenth": .25, "thirty-second": .125}


def pitch_to_midi(pitch: str) -> int:
    match = re.fullmatch(r"([A-G])([#b]?)(-?\d+)", pitch)
    if not match:
        raise ValueError(f"Invalid pitch: {pitch}")
    letter, accidental, octave = match.groups()
    offset = {"": 0, "#": 1, "b": -1}[accidental]
    midi = 12 * (int(octave) + 1) + NOTE_BASE[letter] + offset
    if not 0 <= midi <= 127:
        raise ValueError(f"Pitch outside MIDI range: {pitch}")
    return midi


def event_pitch(event: dict, branch: int) -> int | None:
    if event.get("note") in {"rest", "x", None} and "notes" not in event:
        return None
    pitches = event.get("notes")
    if pitches:
        selected = pitches[min(branch, len(pitches) - 1)]
        if selected in {"rest", "x", None}:
            return None
        return pitch_to_midi(selected)
    return pitch_to_midi(event["note"])


def branch_value(event: dict, key: str, branch: int, default=False):
    """Return a branch-specific event property when the JSON supplies one."""
    value = event.get(key, default)
    if isinstance(value, list):
        return value[min(branch, len(value) - 1)] if value else default
    if isinstance(value, dict):
        return value.get(str(branch), value.get(branch, default))
    return value


def elapsed_seconds(beats: float, bpm0: float, bpm1: float, ratio: float) -> float:
    if not all(math.isfinite(x) and x > 0 for x in (beats, bpm0, bpm1, ratio)):
        raise ValueError("Beats, tempo and speed ratio must be finite and positive")
    bpm0 *= ratio
    bpm1 *= ratio
    if abs(bpm1 - bpm0) < 1e-9:
        return beats * 60.0 / bpm0
    slope = (bpm1 - bpm0) / beats
    return 60.0 / slope * math.log(bpm1 / bpm0)


def normalize_score(score: dict) -> dict:
    """Validate the supported score model before either output is written."""
    score = dict(score)
    # Unsupported playback fields must not look as though they were honored.
    unsupported = {"tempo_changes", "tempo_ramps", "swing", "transpose",
                   "repeats", "voltas", "grace", "glissando", "tremolo",
                   "microtones", "tempo_curve", "frequency", "frequency_hz"}
    measures = []
    bpm = float(score.get("tempo_bpm", 72))
    meter = score.get("time_signature")
    ids = set()
    for raw_index, raw in enumerate(score.get("measures", []), 1):
        measure = {"events": raw} if isinstance(raw, list) else dict(raw)
        number = measure.setdefault("number", raw_index)
        if not isinstance(number, (int, str)) or isinstance(number, bool) or number in ids:
            raise ValueError(f"Invalid or duplicate measure number: {number!r}")
        ids.add(number)
        for record in (score, measure, *measure.get("events", [])):
            bad = unsupported.intersection(record)
            if bad:
                raise ValueError(f"m{number}: unsupported playback fields {sorted(bad)}; use an adapter")
            if record.get("uncertain"):
                raise ValueError(f"m{number}: unresolved reading: {record['uncertain']}")
        state = next((s for s in score.get("state_spans", [])
                      if isinstance(number, int) and s["start_measure"] <= number <= s["end_measure"]), {})
        declared = measure.get("time_signature", state.get("meter", meter))
        if declared is None:
            raise ValueError(f"m{number}: time_signature or state_spans meter required")
        if state and measure.get("time_signature", state["meter"]) != state["meter"]:
            raise ValueError(f"m{number}: meter disagrees with state_spans")
        match = re.fullmatch(r"(\d+)/(\d+)", declared)
        if not match or min(map(int, match.groups())) <= 0:
            raise ValueError(f"m{number}: invalid time_signature {declared!r}")
        numerator, denominator = map(int, match.groups())
        expected = numerator * 4 / denominator
        events = []
        for raw_event in measure.get("events", []):
            event = dict(raw_event)
            if {"tempo_bpm", "tempo_end_bpm", "time_signature"}.intersection(event):
                raise ValueError(f"m{number}: event-local tempo/meter needs an adapter; use measure fields")
            if "beats" not in event:
                name = str(event.get("duration", ""))
                factor = 1
                for prefix, multiplier in (("double-dotted-", 1.75), ("dotted-", 1.5)):
                    if name.startswith(prefix):
                        name, factor = name[len(prefix):], multiplier
                        break
                if name not in DURATIONS:
                    raise ValueError(f"m{number}: beats or supported duration required")
                event["beats"] = DURATIONS[name] * factor
            beats = float(event["beats"])
            if not math.isfinite(beats) or beats <= 0:
                raise ValueError(f"m{number}: beats must be finite and positive")
            event["beats"] = beats
            if ("note" in event) == ("notes" in event):
                raise ValueError(f"m{number}: supply exactly one of note or notes")
            pitches = event.get("notes", [event.get("note")])
            if not isinstance(pitches, list) or not 1 <= len(pitches) <= 2:
                raise ValueError(f"m{number}: this renderer supports one or two branches")
            for pitch in pitches:
                if pitch not in ("rest", "x"):
                    pitch_to_midi(pitch)
            for flag in ("tie_to_next", "tie_from_prev", "slur_to_next", "slur_from_prev", "staccato"):
                value = event.get(flag, False)
                values = value if isinstance(value, list) else list(value.values()) if isinstance(value, dict) else [value]
                if not all(isinstance(v, bool) for v in values):
                    raise ValueError(f"m{number}: {flag} must contain booleans")
                if isinstance(value, list) and not 1 <= len(value) <= 2:
                    raise ValueError(f"m{number}: invalid branch flags")
                if isinstance(value, dict) and set(value) - {"0", "1", 0, 1}:
                    raise ValueError(f"m{number}: branch keys must be 0 or 1")
            for connector in ("tie", "slur"):
                if connector in event and event[connector] not in ("start", "continue", "stop"):
                    raise ValueError(f"m{number}: invalid {connector} state")
            factor = float(event.get("fermata_factor",
                           score.get("fermata_factor", 1.55) if event.get("fermata") else 1))
            if not math.isfinite(factor) or factor < 1:
                raise ValueError(f"m{number}: fermata_factor must be finite and at least 1")
            event["fermata_factor"] = factor
            events.append(event)
        total = sum(e["beats"] for e in events)
        partial = measure.get("allow_incomplete", False)
        if not events or (partial and total > expected+1e-7) or (not partial and abs(total-expected) > 1e-7):
            raise ValueError(f"m{number}: {total:g} beats, expected {expected:g}; declare genuine partial bars")
        start_bpm = float(measure.get("tempo_bpm", bpm))
        end_bpm = float(measure.get("tempo_end_bpm", start_bpm))
        elapsed_seconds(total, start_bpm, end_bpm, 1)
        measure.update(events=events, time_signature=declared, tempo_bpm=start_bpm,
                       tempo_end_bpm=end_bpm)
        measures.append(measure)
        bpm, meter = end_bpm, declared
    if not measures:
        raise ValueError("Score must contain measures")
    order = score.get("performance_order", [m["number"] for m in measures])
    if not isinstance(order, list) or not order or any(n not in ids for n in order):
        raise ValueError("performance_order must reference existing printed measure numbers")
    if float(score.get("tuning_a4_hz", 440)) != 440 or score.get("temperament", "12tet") != "12tet":
        raise ValueError("This renderer supports A4=440 and 12tet only; use a tuning-aware engine")
    score.update(measures=measures, performance_order=order)
    return score


def flatten(score: dict, branch: int, ratio: float) -> list[dict]:
    score = normalize_score(score)
    if branch not in (0, 1):
        raise ValueError("branch must be 0 or 1")
    output: list[dict] = []
    current_time = 0.0
    by_number = {m["number"]: m for m in score["measures"]}
    for occurrence, number in enumerate(score["performance_order"], 1):
        measure = by_number[number]
        events = measure["events"]
        total_beats = sum(float(e["beats"]) for e in events)
        start_bpm = float(measure.get("tempo_bpm", score.get("tempo_bpm", 72)))
        end_bpm = float(measure.get("tempo_end_bpm", start_bpm))
        beat_cursor = 0.0
        for event_index, event in enumerate(events):
            beats = float(event["beats"])
            frac0 = beat_cursor / total_beats if total_beats else 0.0
            frac1 = (beat_cursor + beats) / total_beats if total_beats else 1.0
            bpm0 = start_bpm + (end_bpm - start_bpm) * frac0
            bpm1 = start_bpm + (end_bpm - start_bpm) * frac1
            seconds = elapsed_seconds(beats, bpm0, bpm1, ratio)
            seconds *= event["fermata_factor"]
            item = dict(event)
            for key in ("tie_to_next", "tie_from_prev", "slur_to_next", "slur_from_prev", "staccato"):
                item[key] = bool(branch_value(event, key, branch, False))
            for connector in ("tie", "slur"):
                state = event.get(connector)
                if state in ("start", "continue"):
                    item[f"{connector}_to_next"] = True
                if state in ("stop", "continue"):
                    item[f"{connector}_from_prev"] = True
            item.update(
                measure=measure["number"],
                occurrence=occurrence,
                event_index=event_index,
                beat=beat_cursor,
                start=current_time,
                seconds=seconds,
                start_tick=round(current_time * 2 * TICKS_PER_QUARTER),
                ticks=round((current_time + seconds) * 2 * TICKS_PER_QUARTER)
                      - round(current_time * 2 * TICKS_PER_QUARTER),
                midi=event_pitch(event, branch),
                tempo_bpm=bpm0 * ratio,
            )
            output.append(item)
            current_time += seconds
            beat_cursor += beats
    connect_events(output)
    return output


def connect_events(events: list[dict]) -> None:
    """Infer the other endpoint from either explicit endpoint; never infer ties from pitch alone."""
    for connector in ("tie", "slur"):
        incoming, outgoing = f"{connector}_from_prev", f"{connector}_to_next"
        if events[0].get(incoming) or events[-1].get(outgoing):
            raise ValueError(f"Dangling {connector} at performed-range boundary; resolve the cut explicitly")
        for previous, current in zip(events, events[1:]):
            if previous.get(outgoing) or current.get(incoming):
                if (previous["midi"] is None or current["midi"] is None
                        or previous.get("unpitched") or current.get("unpitched")):
                    raise ValueError(f"{connector} crosses a rest/unpitched event at m{current['measure']}")
                if connector == "tie" and previous["midi"] != current["midi"]:
                    raise ValueError(f"Tie crosses different pitches at m{current['measure']}")
                if previous.get("staccato"):
                    raise ValueError("Staccato with a tie/slur needs an explicit articulation adapter")
                previous[outgoing] = current[incoming] = True


def merge_ties(events: list[dict]) -> list[dict]:
    events = [dict(event) for event in events]
    if events:
        connect_events(events)
    merged: list[dict] = []
    for event in events:
        if (
            merged
            and event.get("tie_from_prev")
            and merged[-1].get("tie_to_next")
            and event["midi"] == merged[-1]["midi"]
            and event["midi"] is not None
        ):
            merged[-1]["seconds"] += event["seconds"]
            merged[-1]["ticks"] += event["ticks"]
            merged[-1]["tie_to_next"] = event.get("tie_to_next", False)
            merged[-1]["slur_to_next"] = event.get("slur_to_next", False)
        else:
            merged.append(dict(event))
    return merged


def synth_note(midi: int, seconds: float, attack: float, release: float) -> np.ndarray:
    count = max(1, round(seconds * SAMPLE_RATE))
    t = np.arange(count, dtype=np.float64) / SAMPLE_RATE
    freq = 440.0 * 2.0 ** ((midi - 69) / 12.0)
    # A steady piano/organ hybrid makes pitch easy to hear without dying away.
    signal = (
        np.sin(2 * np.pi * freq * t)
        + 0.28 * np.sin(2 * np.pi * freq * 2 * t)
        + 0.10 * np.sin(2 * np.pi * freq * 3 * t)
    )
    envelope = np.ones(count, dtype=np.float64) * 0.72
    attack_n = min(count, max(1, round(attack * SAMPLE_RATE)))
    envelope[:attack_n] = np.linspace(0.0, 1.0, attack_n)
    if count > attack_n:
        decay_n = min(count - attack_n, round(0.10 * SAMPLE_RATE))
        envelope[attack_n : attack_n + decay_n] = np.linspace(1.0, 0.72, decay_n)
    release_n = min(count, max(1, round(release * SAMPLE_RATE)))
    envelope[-release_n:] *= np.linspace(1.0, 0.0, release_n)
    return signal * envelope * 0.32


def synth_click(seconds: float) -> np.ndarray:
    count = max(1, round(seconds * SAMPLE_RATE))
    t = np.arange(count, dtype=np.float64) / SAMPLE_RATE
    return 0.22 * np.sin(2 * np.pi * 1300 * t) * np.exp(-t * 45)


def render_wav(events: list[dict], path: Path) -> None:
    end_time = max((e["start"] + e["seconds"] for e in events), default=0) + 0.12
    audio = np.zeros(round(end_time * SAMPLE_RATE), dtype=np.float64)
    for event in events:
        if event.get("note") == "rest":
            continue
        start = round(event["start"] * SAMPLE_RATE)
        if event.get("unpitched") or event.get("note") == "x":
            sound = synth_click(min(event["seconds"], 0.12))
        elif event["midi"] is not None:
            slur_in = bool(event.get("slur_from_prev"))
            slur_out = bool(event.get("slur_to_next"))
            staccato = bool(event.get("staccato"))
            extension = 0.015 if slur_out else 0.0
            if staccato:
                gate = event["seconds"] * 0.55
            else:
                gate = event["seconds"] + extension if slur_out else max(.001, event["seconds"]-.018)
            sound = synth_note(
                event["midi"],
                gate,
                attack=0.0025 if slur_in else 0.012,
                release=0.015 if slur_out else (0.020 if staccato else 0.025),
            )
        else:
            continue
        stop = min(len(audio), start + len(sound))
        audio[start:stop] += sound[: stop - start]
    peak = float(np.max(np.abs(audio))) if len(audio) else 0.0
    if peak > 0:
        audio *= 0.92 / peak
    pcm = np.asarray(np.clip(audio, -1, 1) * 32767, dtype="<i2")
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(pcm.tobytes())


def variable_length(value: int) -> bytes:
    buffer = value & 0x7F
    output = bytearray()
    while value >> 7:
        value >>= 7
        buffer <<= 8
        buffer |= (value & 0x7F) | 0x80
    while True:
        output.append(buffer & 0xFF)
        if buffer & 0x80:
            buffer >>= 8
        else:
            break
    return bytes(output)


def render_midi(events: list[dict], path: Path) -> None:
    # Performance MIDI: fixed 120 BPM, absolute-second timing shared with WAV.
    # It preserves playback timing, not an editable notation tempo map.
    records: list[tuple[int, int, bytes]] = [(0, 0, b"\xff\x51\x03\x07\xa1\x20")]
    ticks_per_second = 2 * TICKS_PER_QUARTER
    for event in events:
        if event["midi"] is None or event.get("unpitched") or event.get("note") == "x":
            continue
        start_tick = round(event["start"] * ticks_per_second)
        duration = event["seconds"] * (.55 if event.get("staccato") else 1)
        end_tick = max(start_tick+1, round((event["start"]+duration) * ticks_per_second))
        records.append((start_tick, 2, bytes((0x90, event["midi"], 88))))
        records.append((end_tick, 1, bytes((0x80, event["midi"], 0))))
    records.sort(key=lambda r: (r[0], r[1]))
    track = bytearray()
    last_tick = 0
    for tick, _, payload in records:
        track.extend(variable_length(tick - last_tick))
        track.extend(payload)
        last_tick = tick
    end_tick = round(max((e["start"]+e["seconds"] for e in events), default=0) * ticks_per_second)
    track.extend(variable_length(max(0, end_tick-last_tick)) + b"\xff\x2f\x00")
    header = b"MThd" + struct.pack(">LHHH", 6, 0, 1, TICKS_PER_QUARTER)
    path.write_bytes(header + b"MTrk" + struct.pack(">L", len(track)) + track)


def has_divisi(score: dict) -> bool:
    return any(len(event.get("notes", [])) == 2 for m in score["measures"] for event in m["events"])


def main() -> None:
    parser = argparse.ArgumentParser(description="Render variable-tempo, tie-aware and slur-aware BASS practice tracks.")
    parser.add_argument("json_path", type=Path)
    parser.add_argument("--out-dir", type=Path)
    parser.add_argument("--stem")
    parser.add_argument("--slow-ratio", type=float, default=0.75)
    parser.add_argument("--no-slow", action="store_true")
    args = parser.parse_args()
    if not 0.25 <= args.slow_ratio < 1.0:
        raise ValueError("--slow-ratio must be in [0.25, 1.0)")
    score = normalize_score(json.loads(args.json_path.read_text(encoding="utf-8-sig")))
    out_dir = args.out_dir or args.json_path.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = args.stem or re.sub(r"[^a-z0-9]+", "-", args.json_path.stem.lower()).strip("-") or "score"
    branches = [(0, "bass1")]
    if has_divisi(score):
        branches.append((1, "bass2"))
    created = []
    prepared = []
    for branch, label in branches:
        speeds = [(1.0, "original")]
        if not args.no_slow:
            speeds.append((args.slow_ratio, f"slow-{round(args.slow_ratio*100)}pct"))
        for ratio, suffix in speeds:
            events = merge_ties(flatten(score, branch, ratio))
            prepared.append((label, ratio, suffix, events))
    # Finish validation for every branch before writing a partial practice pack.
    for label, ratio, suffix, events in prepared:
        wav_path = out_dir / f"{stem}-{label}-{suffix}.wav"
        render_wav(events, wav_path)
        created.append(str(wav_path))
        if ratio == 1.0:
            midi_path = out_dir / f"{stem}-{label}.mid"
            render_midi(events, midi_path)
            created.append(str(midi_path))
    table = ["# "+str(score.get("title", stem)), "",
             "|Measure|Notes and quarter-note beats|", "|---|---|"]
    for measure in score["measures"]:
        values = []
        for e in measure["events"]:
            pitch = e.get("note") or "/".join(e["notes"])
            flags = {k: e[k] for k in ("tie", "slur", "tie_to_next", "tie_from_prev",
                     "slur_to_next", "slur_from_prev", "staccato") if e.get(k)}
            if e.get("fermata_factor", 1) != 1:
                flags["fermata_factor"] = e["fermata_factor"]
            values.append(f"{pitch}:{e['beats']:g}" + (f" {flags}" if flags else ""))
        table.append(f"|{measure.get('printed_measure', measure['number'])}|{' ; '.join(values)}|")
    table.extend(["", "Performed order: "+", ".join(map(str, score["performance_order"]))])
    table_path = out_dir / f"{stem}-measures.md"
    table_path.write_text("\n".join(table)+"\n", encoding="utf-8")
    created.append(str(table_path))
    print(json.dumps({"created": created}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
