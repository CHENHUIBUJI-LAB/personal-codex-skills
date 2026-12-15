"""Add ensemble cues to long written rests of an aligned piano practice WAV."""
import argparse
import json
import math
import wave
from pathlib import Path

import numpy as np

from expression import gain
from render_variable_practice import SAMPLE_RATE as SR, flatten, has_divisi, merge_ties, normalize_score


def load(path):
    return normalize_score(json.loads(path.read_text(encoding="utf-8-sig")))


def clock(events):
    return [(e["measure"], round(e["start"] * SR), e["tempo_bpm"])
            for e in events if e["event_index"] == 0]


def end(event):
    return round((event["start"] + event["seconds"]) * SR)


def gaps(streams, minimum):
    start = None
    beats = 0
    for group in zip(*streams, strict=True):
        event = group[0]
        if all(e["midi"] is None and not e.get("unpitched") and e.get("note") != "x"
               and "x" not in (e.get("notes") or []) for e in group):
            if start is None:
                start = round(event["start"] * SR)
            beats += event["beats"]
        else:
            if beats + 1e-8 >= minimum and start is not None:
                yield start, round(event["start"] * SR)
            start, beats = None, 0
    if start is not None and beats + 1e-8 >= minimum:
        yield start, end(streams[0][-1])


def add_note(buffer, start, stop, midi, tone, offset, event=None):
    t = np.arange(stop - start) / SR
    frequency = 440 * 2 ** ((midi - 69) / 12)
    phase = 2 * np.pi * frequency * (t + offset / SR)
    weights = (1, .18, .065, .02) if tone == "flute" else (1, .56, .38, .27, .21, .15, .1, .06)
    signal = np.zeros_like(t)
    for harmonic, weight in enumerate(weights, 1):
        if frequency * harmonic < SR / 2:
            signal += weight * np.sin(harmonic * phase)
    attack = .025 if tone == "flute" else .055
    envelope = np.minimum(1, np.minimum(t / attack, t[::-1] / .035))
    if event is not None:
        signal *= gain(event, t + start / SR, practice=True)
    buffer[start:stop] += signal * envelope


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    parser.add_argument("solo", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("others", type=Path, nargs="+")
    parser.add_argument("--tone", choices=["flute", "strings"], default="flute")
    parser.add_argument("--continuous", action="store_true", help="Quiet guide throughout the performance")
    parser.add_argument("--min-beats", type=float, default=4)
    parser.add_argument("--ratio", type=float, default=1)
    parser.add_argument("--branch", type=int, choices=[1, 2])
    args = parser.parse_args()
    if not all(math.isfinite(x) and x > 0 for x in (args.min_beats, args.ratio)):
        parser.error("ratio and min-beats must be positive")
    score = load(args.target)
    branches = range(2 if has_divisi(score) else 1)
    if args.branch:
        if args.branch - 1 not in branches:
            parser.error("missing target branch")
        branches = [args.branch - 1]
    streams = [flatten(score, i, args.ratio) for i in branches]
    target = streams[0]
    windows = [(0, end(target[-1]))] if args.continuous else list(gaps(streams, args.min_beats))
    with wave.open(str(args.solo), "rb") as source:
        if source.getparams()[:3] != (2, 2, SR) or abs(source.getnframes() - end(target[-1]) - .12 * SR) > 1:
            parser.error("expected matching 48 kHz stereo PCM16 solo WAV at this speed")
        pcm = np.frombuffer(source.readframes(source.getnframes()), "<i2").reshape(-1, 2).copy()
    guide = np.zeros(len(pcm), dtype=np.float32)
    seen = {args.target.resolve()}
    notes = set()
    for path in args.others:
        if path.resolve() in seen:
            parser.error(f"duplicate part file: {path}")
        seen.add(path.resolve())
        other = load(path)
        for branch in range(2 if has_divisi(other) else 1):
            events = flatten(other, branch, args.ratio)
            if clock(events) != clock(target) or end(events[-1]) != end(target[-1]):
                parser.error(f"performance timeline mismatch: {path}")
            for event in merge_ties(events):
                if event["midi"] is None:
                    continue
                first = round(event["start"] * SR)
                last = end(event)
                if event.get("staccato"):
                    last = first + round(.55 * (last - first))
                for left, right in windows:
                    a, b = max(first, left), min(last, right)
                    key = (a, b, event["midi"])
                    if a < b and key not in notes:
                        notes.add(key)
                        add_note(guide, a, b, event["midi"], args.tone, a - first, event)
    peak = float(np.max(np.abs(guide)))
    if not peak:
        print("No sounding cues; use solo.")
        return
    guide *= (5040 if args.continuous else 7000) / peak
    for a, b in windows:
        # Preserve the piano release and leave headroom at the rest boundary.
        section = pcm[a:b]
        room = np.maximum(0, 31128 - np.abs(section.astype(np.int32)).max(axis=1))
        section += np.clip(guide[a:b], -room, room).astype("<i2")[:, None]
    with args.output.open("xb") as handle, wave.open(handle, "wb") as dest:
        dest.setparams((2, 2, SR, 0, "NONE", "not compressed"))
        dest.writeframes(pcm.tobytes())
    print(args.tone, "cue windows (seconds)", [(round(a/SR, 3), round(b/SR, 3))
                                                for a, b in windows if np.any(guide[a:b])])


if __name__ == "__main__":
    main()
