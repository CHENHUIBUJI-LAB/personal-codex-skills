from __future__ import annotations

import argparse
import json
import math
import re
import struct
import wave
from pathlib import Path
from typing import Any

import numpy as np


SAMPLE_RATE = 44_100
PPQ = 480

DURATIONS = {
    "whole": 4.0,
    "half": 2.0,
    "quarter": 1.0,
    "eighth": 0.5,
    "sixteenth": 0.25,
    "thirty-second": 0.125,
}

NOTE_NAMES = {
    "C": 0,
    "C#": 1,
    "Db": 1,
    "D": 2,
    "D#": 3,
    "Eb": 3,
    "E": 4,
    "F": 5,
    "F#": 6,
    "Gb": 6,
    "G": 7,
    "G#": 8,
    "Ab": 8,
    "A": 9,
    "A#": 10,
    "Bb": 10,
    "B": 11,
}


def parse_time_signature(value: str) -> float:
    match = re.fullmatch(r"\s*(\d+)\s*/\s*(\d+)\s*", value)
    if not match:
        raise ValueError(f"Invalid time_signature: {value!r}")
    numerator = int(match.group(1))
    denominator = int(match.group(2))
    return numerator * (4.0 / denominator)


def duration_to_beats(value: str) -> float:
    value = value.strip().lower()
    multiplier = 1.0
    if value.startswith("double-dotted-"):
        multiplier = 1.75
        value = value.removeprefix("double-dotted-")
    elif value.startswith("dotted-"):
        multiplier = 1.5
        value = value.removeprefix("dotted-")
    if value not in DURATIONS:
        raise ValueError(f"Unsupported duration: {value!r}")
    return DURATIONS[value] * multiplier


def event_beats(event: dict[str, Any]) -> float:
    if "beats" in event:
        return float(event["beats"])
    if "duration" in event:
        return duration_to_beats(str(event["duration"]))
    raise ValueError(f"Event missing beats/duration: {event}")


def note_to_midi(note: str) -> int:
    match = re.fullmatch(r"([A-G](?:#|b)?)(-?\d+)", note)
    if not match:
        raise ValueError(f"Invalid note name: {note!r}")
    pitch = match.group(1)
    octave = int(match.group(2))
    return (octave + 1) * 12 + NOTE_NAMES[pitch]


def normalize_measures(score: dict[str, Any]) -> list[dict[str, Any]]:
    normalized = []
    for index, measure in enumerate(score["measures"], start=1):
        if isinstance(measure, list):
            events = measure
            allow_incomplete = False
        elif isinstance(measure, dict):
            events = measure.get("events", [])
            allow_incomplete = bool(measure.get("allow_incomplete", False))
        else:
            raise ValueError(f"Measure {index} must be a list or object")
        normalized.append(
            {
                "number": index,
                "allow_incomplete": allow_incomplete,
                "events": [dict(event) for event in events],
            }
        )
    return normalized


def flatten_events(score: dict[str, Any]) -> list[dict[str, Any]]:
    expected = parse_time_signature(score.get("time_signature", "4/4"))
    fermata_factor = float(score.get("fermata_factor", 1.5))
    measures = normalize_measures(score)
    flattened: list[dict[str, Any]] = []
    score_onset = 0.0
    performance_onset = 0.0

    for measure in measures:
        measure_beat = 0.0
        for event_index, event in enumerate(measure["events"], start=1):
            note = str(event.get("note", "")).strip()
            if not note:
                raise ValueError(
                    f"Measure {measure['number']} event {event_index} missing note"
                )
            beats = event_beats(event)
            if beats <= 0:
                raise ValueError(
                    f"Measure {measure['number']} event {event_index} has nonpositive beats"
                )
            perf_beats = beats * fermata_factor if event.get("fermata") else beats
            flattened.append(
                {
                    **event,
                    "measure": measure["number"],
                    "measure_beat": measure_beat,
                    "score_onset_beats": score_onset,
                    "performance_onset_beats": performance_onset,
                    "note": note,
                    "beats": beats,
                    "performance_beats": perf_beats,
                    "raw_event_index": event_index,
                }
            )
            measure_beat += beats
            score_onset += beats
            performance_onset += perf_beats

        if not measure["allow_incomplete"] and abs(measure_beat - expected) > 1e-6:
            raise ValueError(
                f"Measure {measure['number']} has {measure_beat:g} beats; expected {expected:g}"
            )

    return flattened


def tie_to_next(event: dict[str, Any]) -> bool:
    tie = str(event.get("tie", "")).lower()
    return bool(event.get("tie_to_next")) or tie in {"start", "continue"}


def tie_from_previous(event: dict[str, Any]) -> bool:
    tie = str(event.get("tie", "")).lower()
    return bool(event.get("tie_from_prev")) or tie in {"continue", "stop"}


def merge_ties(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rendered: list[dict[str, Any]] = []
    pending_tie = False
    for event in events:
        event = dict(event)
        if event["note"].lower() == "rest":
            rendered.append(event)
            pending_tie = False
            continue

        should_merge = pending_tie or tie_from_previous(event)
        if should_merge:
            if not rendered:
                raise ValueError("Tie continuation appears before any note")
            previous = rendered[-1]
            if previous["note"] != event["note"]:
                raise ValueError(
                    f"Tie crosses different pitches: {previous['note']} -> {event['note']} "
                    f"near measure {event['measure']}"
                )
            previous["beats"] += event["beats"]
            previous["performance_beats"] += event["performance_beats"]
            previous.setdefault("tie_chain", []).append(
                {
                    "measure": event["measure"],
                    "measure_beat": event["measure_beat"],
                    "beats": event["beats"],
                }
            )
        else:
            rendered.append(event)
        pending_tie = tie_to_next(event)
    return rendered


def beat_seconds(beats: float, bpm: float) -> float:
    return beats * 60.0 / bpm


def piano_tone(midi_note: int, seconds: float) -> np.ndarray:
    n = max(1, int(seconds * SAMPLE_RATE))
    t = np.arange(n, dtype=np.float64) / SAMPLE_RATE
    freq = 440.0 * 2.0 ** ((midi_note - 69) / 12.0)
    tone = (
        1.00 * np.sin(2 * math.pi * freq * t)
        + 0.42 * np.sin(2 * math.pi * freq * 2.001 * t)
        + 0.20 * np.sin(2 * math.pi * freq * 3.006 * t)
        + 0.08 * np.sin(2 * math.pi * freq * 4.01 * t)
    )
    tone /= np.max(np.abs(tone)) + 1e-9

    attack = min(int(0.018 * SAMPLE_RATE), n)
    decay = min(int(0.16 * SAMPLE_RATE), max(0, n - attack))
    release = min(int(0.28 * SAMPLE_RATE), max(0, n - attack - decay))
    sustain_len = max(0, n - attack - decay - release)
    parts = []
    if attack:
        parts.append(np.linspace(0.0, 1.0, attack, endpoint=False))
    if decay:
        parts.append(np.linspace(1.0, 0.55, decay, endpoint=False))
    if sustain_len:
        parts.append(np.full(sustain_len, 0.55))
    if release:
        parts.append(np.linspace(0.55, 0.0, release))
    env = np.concatenate(parts) if parts else np.ones(n)
    if len(env) < n:
        env = np.pad(env, (0, n - len(env)), mode="edge")
    return tone[:n] * env[:n]


def render_wav(path: Path, events: list[dict[str, Any]], bpm: float) -> None:
    total_beats = max(
        event["performance_onset_beats"] + event["performance_beats"]
        for event in events
    )
    total_seconds = beat_seconds(total_beats, bpm) + 1.2
    audio = np.zeros(int(total_seconds * SAMPLE_RATE), dtype=np.float64)

    for event in events:
        note = event["note"]
        if note.lower() == "rest":
            continue
        seconds = beat_seconds(event["performance_beats"], bpm)
        gap_factor = 0.995 if event.get("slur") else 0.96
        tone = piano_tone(note_to_midi(note), max(0.08, seconds * gap_factor)) * 0.55
        start = int(beat_seconds(event["performance_onset_beats"], bpm) * SAMPLE_RATE)
        end = min(start + len(tone), len(audio))
        audio[start:end] += tone[: end - start]

    for delay_seconds, gain in [(0.09, 0.16), (0.18, 0.08), (0.32, 0.045)]:
        delay = int(delay_seconds * SAMPLE_RATE)
        audio[delay:] += audio[:-delay] * gain

    peak = np.max(np.abs(audio)) + 1e-9
    audio = np.clip(audio / peak * 0.88, -1.0, 1.0)
    pcm = (audio * 32767).astype("<i2")
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(pcm.tobytes())


def vlq(value: int) -> bytes:
    chunks = [value & 0x7F]
    value >>= 7
    while value:
        chunks.append((value & 0x7F) | 0x80)
        value >>= 7
    return bytes(reversed(chunks))


def midi_event(delta: int, payload: bytes) -> bytes:
    return vlq(delta) + payload


def render_midi(path: Path, events: list[dict[str, Any]], bpm: float) -> None:
    tempo = round(60_000_000 / bpm)
    track = bytearray()
    track += midi_event(0, b"\xff\x51\x03" + tempo.to_bytes(3, "big"))
    track += midi_event(0, b"\xff\x58\x04\x04\x02\x18\x08")
    track += midi_event(0, bytes([0xC0, 0x00]))

    cursor = 0
    for event in events:
        start = round(event["performance_onset_beats"] * PPQ)
        ticks = round(event["performance_beats"] * PPQ)
        delta = max(0, start - cursor)
        note = event["note"]
        if note.lower() == "rest":
            cursor = start + ticks
            continue
        midi_note = note_to_midi(note)
        track += midi_event(delta, bytes([0x90, midi_note, 78]))
        track += midi_event(ticks, bytes([0x80, midi_note, 0]))
        cursor = start + ticks

    track += midi_event(0, b"\xff\x2f\x00")
    header = b"MThd" + struct.pack(">LHHH", 6, 0, 1, PPQ)
    body = b"MTrk" + struct.pack(">L", len(track)) + bytes(track)
    path.write_bytes(header + body)


def format_beats(beats: float) -> str:
    names = {
        4.0: "whole",
        2.0: "half",
        1.0: "quarter",
        0.5: "eighth",
        0.25: "sixteenth",
        0.125: "thirty-second",
        1.5: "dotted-quarter",
        3.0: "dotted-half",
        0.75: "dotted-eighth",
        0.375: "dotted-sixteenth",
    }
    for value, name in names.items():
        if abs(beats - value) < 1e-9:
            return name
    return f"{beats:g} beats"


def event_label(event: dict[str, Any]) -> str:
    suffixes = []
    if event.get("fermata"):
        suffixes.append("fermata")
    if event.get("slur"):
        suffixes.append(f"slur={event['slur']}")
    if event.get("tie_to_next") or event.get("tie_from_prev") or event.get("tie"):
        suffixes.append("tie")
    if event.get("uncertain"):
        suffixes.append(f"uncertain={event['uncertain']}")
    suffix = f" ({', '.join(suffixes)})" if suffixes else ""
    return f"{event['note']} {format_beats(event['beats'])}{suffix}"


def write_markdown(
    path: Path, score: dict[str, Any], raw_events: list[dict[str, Any]], rendered_events: list[dict[str, Any]]
) -> None:
    title = score.get("title", path.stem)
    lines = [
        f"# {title}",
        "",
        f"- Tempo: quarter note = {score.get('tempo_bpm', 60)}",
        f"- Time signature: {score.get('time_signature', '4/4')}",
        f"- Key signature: {score.get('key_signature', 'unspecified')}",
        "",
        "| Measure | Raw transcription |",
        "| --- | --- |",
    ]
    measure_numbers = sorted({event["measure"] for event in raw_events})
    for measure_number in measure_numbers:
        measure_events = [
            event_label(event)
            for event in raw_events
            if event["measure"] == measure_number
        ]
        lines.append(f"| {measure_number} | {'; '.join(measure_events)} |")

    uncertain = [event for event in raw_events if event.get("uncertain")]
    if uncertain:
        lines.extend(["", "## Uncertain readings", ""])
        for event in uncertain:
            lines.append(
                f"- Measure {event['measure']} beat {event['measure_beat']:g}: "
                f"{event['note']} - {event['uncertain']}"
            )

    tied = [event for event in rendered_events if event.get("tie_chain")]
    if tied:
        lines.extend(["", "## Tie merges", ""])
        for event in tied:
            lines.append(
                f"- Measure {event['measure']} beat {event['measure_beat']:g}: "
                f"{event['note']} sustained to {event['beats']:g} beats"
            )

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def safe_title(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "-", value.strip()).strip("-")
    return cleaned or "score"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Render a measure-validated score transcription JSON to WAV and MIDI."
    )
    parser.add_argument("json_path", type=Path)
    parser.add_argument("--out-dir", type=Path, default=None)
    args = parser.parse_args()

    score = json.loads(args.json_path.read_text(encoding="utf-8"))
    bpm = float(score.get("tempo_bpm", 60))
    if bpm <= 0:
        raise ValueError("tempo_bpm must be positive")

    raw_events = flatten_events(score)
    rendered_events = merge_ties(raw_events)
    title = safe_title(str(score.get("title") or args.json_path.stem))
    out_dir = args.out_dir or args.json_path.parent
    out_dir.mkdir(parents=True, exist_ok=True)

    wav_path = out_dir / f"{title}.wav"
    midi_path = out_dir / f"{title}.mid"
    md_path = out_dir / f"{title}_transcription.md"
    events_path = out_dir / f"{title}_events.json"

    render_wav(wav_path, rendered_events, bpm)
    render_midi(midi_path, rendered_events, bpm)
    write_markdown(md_path, score, raw_events, rendered_events)
    events_path.write_text(
        json.dumps(
            {
                "raw_events": raw_events,
                "rendered_events": rendered_events,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print(wav_path)
    print(midi_path)
    print(md_path)
    print(events_path)


if __name__ == "__main__":
    main()
