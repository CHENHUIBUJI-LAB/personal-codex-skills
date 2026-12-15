from __future__ import annotations

import argparse
import json
import math
import re
import struct
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np
from expression import SOUNDS, attach_dynamics, noise_voice, gain, piano_gain


SAMPLE_RATE = 48_000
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
            if score.get('role') == 'piano' and 'notes' in event:
                if not isinstance(pitches, list) or not pitches or any(p in ('rest','x') for p in pitches):
                    raise ValueError('Expected a nonempty pitched piano chord')
                if any(isinstance(event.get(k), (list,dict)) for k in ('tie_to_next','tie_from_prev')):
                    raise ValueError('Separate independently tied piano notes into layers')
            elif not isinstance(pitches, list) or not 1 <= len(pitches) <= 2:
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


def at_beat(events, beat):
    for e in events:
        delta = beat - e['beat']
        if -1e-8 <= delta <= e['beats'] + 1e-8:
            if delta <= 1e-8:
                return e['start']
            if e.get('clock_points'):
                offsets, times = zip(*e['clock_points'])
                return float(e['bar_start'] + np.interp(beat, offsets, times))
            bpm = e['tempo_bpm'] + (e['end_bpm']-e['tempo_bpm'])*delta/e['beats']
            return e['start'] + elapsed_seconds(delta, e['tempo_bpm'], bpm, 1)*e['fermata_factor']
    raise ValueError(f'Beat {beat} outside performed measure')


def beat_clock(events):
    from itertools import groupby
    clock = []
    for occurrence, group in groupby(events, key=lambda e: e['occurrence']):
        bar = list(group)
        first = bar[0]
        count, unit = map(int, first['meter'].split('/'))
        groups = first['beat_groups'] or ([3]*(count//3) if unit == 8 and count >= 6 and count%3 == 0 else [1]*count)
        if sum(groups) != count or any(g <= 0 for g in groups):
            raise ValueError('Invalid beat grouping')
        length = sum(e['beats'] for e in bar)
        offset = first['pickup_offset']
        if offset < 0 or offset + length > count*4/unit + 1e-7:
            raise ValueError('Invalid pickup offset')
        position = -offset
        for index, size in enumerate(groups):
            if position >= length-1e-8:
                break
            if position + size*4/unit > 1e-8:
                clock.append(dict(start=at_beat(bar, max(0,position)), measure=first['measure'],
                                  occurrence=occurrence, meter=first['meter'], beat=index+1,
                                  count=len(groups), strong=index==0 and position>=0))
            position += size*4/unit
    return clock


def flatten(score: dict, branch: int, ratio: float) -> list[dict]:
    score = normalize_score(score)
    if branch not in (0, 1):
        raise ValueError("branch must be 0 or 1")
    output: list[dict] = []
    bars = {}
    current_time = 0.0
    by_number = {m["number"]: m for m in score["measures"]}
    for occurrence, number in enumerate(score["performance_order"], 1):
        measure = by_number[number]
        events = measure["events"]
        total_beats = sum(float(e["beats"]) for e in events)
        start_bpm = float(measure.get("tempo_bpm", score.get("tempo_bpm", 72)))
        end_bpm = float(measure.get("tempo_end_bpm", start_bpm))
        bar_start = current_time
        points = measure.get('clock_points')
        if points:
            if (list(points[0]) != [0, 0] or abs(points[-1][0]-total_beats)>1e-7
                    or any(not math.isfinite(x) for pair in points for x in pair)
                    or any(a>=b or t>=u for (a,t),(b,u) in zip(points, points[1:]))):
                raise ValueError(f'm{number}: expected increasing quarter/second pairs spanning the bar')
            points = [(q, t/ratio) for q,t in points]
            offsets, times = zip(*points)
        elif 'ritard_start' in measure or 'tempo_change_quarter_offset' in measure:
            raise ValueError(f'm{number}: supply reviewed clock_points for within-bar tempo changes')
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
            if points:
                seconds = float(np.interp(beat_cursor+beats, offsets, times) - np.interp(beat_cursor, offsets, times))
                item.update(clock_points=points, bar_start=bar_start)
            if score.get('role') == 'piano' and 'notes' in event:
                item['piano_chord'] = [pitch_to_midi(p) for p in event['notes']]
            item['dynamic'] = branch_value(event, 'dynamic', branch, None)
            kind = event.get('sound', event.get('kind'))
            if event.get('note') == 'x' and kind in SOUNDS:
                item['sound'] = SOUNDS[kind]
            elif 'sound' in event or kind in SOUNDS:
                raise ValueError('Use note x and a supported non-pitched sound')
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
                tempo_bpm=bpm0 * ratio, end_bpm=bpm1 * ratio,
                meter=measure['time_signature'], beat_groups=measure.get('beat_groups'),
                pickup_offset=measure.get('pickup_offset', 0),
            )
            bars.setdefault(occurrence, []).append(item)
            output.append(item)
            current_time += seconds
            beat_cursor += beats
    starts = {}
    quarters = 0
    for occurrence, items in bars.items():
        starts[occurrence] = quarters
        quarters += sum(item['beats'] for item in items)
    attach_dynamics(output, score.get('hairpins', []), branch,
                    lambda occurrence, beat: at_beat(bars[occurrence], beat),
                    lambda occurrence, beat: starts[occurrence] + beat)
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
            if event.get('piano_chord') != merged[-1].get('piano_chord'):
                raise ValueError('Split partially tied piano chords into layers')
            merged[-1]["seconds"] += event["seconds"]
            merged[-1]["ticks"] += event["ticks"]
            merged[-1]["tie_to_next"] = event.get("tie_to_next", False)
            merged[-1]["slur_to_next"] = event.get("slur_to_next", False)
        else:
            merged.append(dict(event))
    return expand_mordents(merged)


def expand_mordents(events: list[dict]) -> list[dict]:
    """Play an explicitly supplied upper neighbour within the written duration."""
    result = []
    for event in events:
        neighbour = event.get("upper_mordent")
        if not neighbour:
            result.append(event)
            continue
        midi = pitch_to_midi(neighbour)
        if event["midi"] is None or midi <= event["midi"]:
            raise ValueError(f"Invalid upper neighbour at m{event['measure']}")
        step = min(.085, event["seconds"] / 4)
        ticks = round(event["ticks"] * step / event["seconds"])
        for i, pitch in enumerate((event["midi"], midi, event["midi"])):
            result.append(dict(event, midi=pitch, start=event["start"] + i * step,
                               start_tick=event["start_tick"] + i * ticks,
                               seconds=step if i < 2 else event["seconds"] - 2 * step,
                               ticks=ticks if i < 2 else event["ticks"] - 2 * ticks,
                               slur_to_next=i < 2 or event.get("slur_to_next", False)))
    return result


@lru_cache(maxsize=1)
def piano_samples() -> dict[int, np.ndarray]:
    path = Path(__file__).resolve().parent.parent / "assets" / "salamander-piano-v8-stereo.npz"
    if not path.is_file():
        raise FileNotFoundError(f"Missing sampled piano bank: {path}. Reinstall the complete skill.")
    with np.load(path, allow_pickle=False) as bank:
        return {root: bank[f"m{root}"].astype(np.float64) / 32768
                for root in range(21, 109, 3)}


def piano_note(midi: int, seconds: float, attack: float = .001,
               release: float = .048) -> np.ndarray:
    """Play a stereo piano recording, repitched from the nearest sampled key."""
    bank = piano_samples()
    root = min(bank, key=lambda key: abs(key-midi))
    sample = bank[root]
    if sample.ndim != 2 or sample.shape[1] != 2:
        raise ValueError("The sampled piano bank must contain stereo recordings")
    count = max(1, round((seconds + release) * SAMPLE_RATE))
    positions = np.arange(count, dtype=np.float64) * 2.0 ** ((midi-root) / 12.0)
    signal = np.stack(
        [np.interp(positions, np.arange(len(sample)), sample[:, channel], right=0.0)
         for channel in range(2)],
        axis=1,
    )
    envelope = np.ones(count, dtype=np.float64)
    attack_n = min(count, max(1, round(min(attack, .002) * SAMPLE_RATE)))
    envelope[:attack_n] = np.linspace(0.0, 1.0, attack_n)
    release_start = min(count, max(1, round(seconds * SAMPLE_RATE)))
    release_n = count - release_start
    if release_n:
        envelope[release_start:] *= np.linspace(1.0, 0.0, release_n) ** 1.35
    return signal * envelope[:, None]


def synth_click(seconds: float) -> np.ndarray:
    count = max(1, round(seconds * SAMPLE_RATE))
    t = np.arange(count, dtype=np.float64) / SAMPLE_RATE
    return 0.22 * np.sin(2 * np.pi * 1300 * t) * np.exp(-t * 45)


def stereo_width(audio: np.ndarray, width: float = .55) -> np.ndarray:
    mid = (audio[:, 0] + audio[:, 1]) * .5
    side = (audio[:, 0] - audio[:, 1]) * .5
    return np.stack([mid + width * side, mid - width * side], axis=1)


@lru_cache(maxsize=1)
def studio_impulse() -> np.ndarray:
    path = Path(__file__).resolve().parent.parent / "assets" / "steinman-recording-suite-ir.wav"
    if not path.is_file():
        raise FileNotFoundError(f"Missing studio ambience impulse: {path}. Reinstall the complete skill.")
    with wave.open(str(path), "rb") as wav:
        if wav.getsampwidth() != 2:
            raise ValueError("Studio ambience impulse must be 16-bit PCM")
        samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
        samples = samples.reshape(-1, wav.getnchannels()).mean(axis=1).astype(np.float64) / 32768
        if wav.getframerate() != SAMPLE_RATE:
            old_positions = np.arange(len(samples)) / wav.getframerate()
            positions = np.arange(round(len(samples) * SAMPLE_RATE / wav.getframerate())) / SAMPLE_RATE
            samples = np.interp(positions, old_positions, samples)
    peak = float(np.max(np.abs(samples)))
    audible = np.flatnonzero(np.abs(samples) > peak * .001)
    samples = samples[:audible[-1] + 1]
    # Remove the measured direct impulse so convolution adds ambience, not a
    # second, comb-filtered copy of the dry piano.
    direct = round(.010 * SAMPLE_RATE)
    samples[:direct] = 0
    fade = round(.015 * SAMPLE_RATE)
    samples[direct:direct + fade] *= np.linspace(0, 1, fade)
    spectrum = np.fft.rfft(samples)
    frequency = np.fft.rfftfreq(len(samples), 1 / SAMPLE_RATE)
    spectrum[(frequency < 90) | (frequency > 10_000)] = 0
    samples = np.fft.irfft(spectrum, len(samples))
    return samples / max(float(np.sqrt(np.mean(samples * samples))), 1e-12)


def convolve_mono(audio: np.ndarray, impulse: np.ndarray) -> np.ndarray:
    length = len(audio) + len(impulse) - 1
    size = 1 << (length - 1).bit_length()
    response = np.fft.rfft(audio, size) * np.fft.rfft(impulse, size)
    return np.fft.irfft(response, size)[:length]


def add_studio_ambience(audio: np.ndarray) -> np.ndarray:
    impulse = studio_impulse()
    mid = audio.mean(axis=1)
    side = (audio[:, 0] - audio[:, 1]) * .5
    wet_mid = convolve_mono(mid, impulse)
    wet_side = convolve_mono(side, impulse)
    wet = np.stack([wet_mid + .16 * wet_side, wet_mid - .16 * wet_side], axis=1)
    wet *= np.sqrt(np.mean(audio * audio)) / max(float(np.sqrt(np.mean(wet * wet))), 1e-12)
    wet *= 10 ** (-25.5 / 20)
    output = audio.copy()
    audible = min(len(output), len(wet))
    output[:audible] += wet[:audible]
    return output


def render_wav(events: list[dict], path: Path, *, practice=True, guides=()) -> None:
    end_time = max((e["start"] + e["seconds"] for e in events), default=0) + 0.12
    audio = np.zeros((round(end_time * SAMPLE_RATE), 2), dtype=np.float64)
    for event in events:
        if event.get("note") == "rest":
            continue
        start = round(event["start"] * SAMPLE_RATE)
        if event.get("unpitched") or event.get("note") == "x":
            if event.get('sound'):
                click = noise_voice(event['sound'], event['seconds'], SAMPLE_RATE, start)
            else:
                click = synth_click(min(event["seconds"], 0.12))
            if event.get('sound') and event.get('accent'):
                click *= 1.12
            sound = np.repeat(click[:, None], 2, axis=1)
        elif event["midi"] is not None:
            slur_out = bool(event.get("slur_to_next"))
            staccato = bool(event.get("staccato"))
            hold = event["seconds"] * .55 if staccato else event["seconds"] + (.035 if slur_out else 0)
            sound = piano_note(
                event["midi"],
                hold,
                attack=.001,
                release=.040 if staccato else (.036 if slur_out else .048),
            )
        else:
            continue
        stop = min(len(audio), start + len(sound))
        if event.get('sound') in ('wind','breath') or ('expression' in event and not event.get('sound')):
            times = np.arange(start, stop) / SAMPLE_RATE
            if event.get('sound'):
                curve = gain(event, times, practice)
            else:
                curve = piano_gain(event, sound, times, SAMPLE_RATE, practice)
            volume = np.broadcast_to(curve, times.shape)[:, None]
        else:
            volume = gain(event, event['start'], practice)
        audio[start:stop] += sound[: stop - start] * volume
    audio = stereo_width(audio)
    rms = float(np.sqrt(np.mean(audio * audio))) if len(audio) else 0.0
    if rms:
        audio *= .148 / rms
    audio = add_studio_ambience(audio)
    if guides:
        from rest_cues import add_note
        guide = np.zeros(len(audio), dtype=np.float32)
        for e in guides:
            if e['midi'] is None:
                continue
            first = round(e['start'] * SAMPLE_RATE)
            duration = e['seconds'] * (.55 if e.get('staccato') else 1)
            last = min(len(audio), first + round(duration * SAMPLE_RATE))
            add_note(guide, first, last, e['midi'], 'flute', 0, e)
        limit = max(1, float(np.max(abs(guide))))
        audio += guide[:, None] * (5040 / 32768 / limit)
    peak = float(np.max(np.abs(audio))) if len(audio) else 0.0
    if peak > .95:
        audio *= .95 / peak
    pcm = np.asarray(np.clip(audio, -1, 1) * 32767, dtype="<i2")
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(2)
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
    records: list[tuple[int, int, bytes]] = [
        (0, 0, b"\xff\x51\x03\x07\xa1\x20"),
    ]
    channels = sorted({int(e.get("channel", 0)) for e in events if e["midi"] is not None}) or [0]
    for channel in channels:
        if channel not in range(16) or channel == 9:
            raise ValueError("Piano MIDI channels must be 0-15 excluding percussion channel 9")
        records.append((0, 0, bytes((0xC0 | channel, 0))))
    ticks_per_second = 2 * TICKS_PER_QUARTER
    for event in events:
        if event["midi"] is None or event.get("unpitched") or event.get("note") == "x":
            continue
        start_tick = round(event["start"] * ticks_per_second)
        duration = event["seconds"] * (.55 if event.get("staccato") else 1)
        end_tick = max(start_tick+1, round((event["start"]+duration) * ticks_per_second))
        channel = int(event.get("channel", 0))
        records.append((start_tick, 2, bytes((0x90 | channel, event["midi"], 88))))
        records.append((end_tick, 1, bytes((0x80 | channel, event["midi"], 0))))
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
    return (len(score.get("branch_names", [])) == 2
            or any(len(event.get("notes", [])) == 2 for m in score["measures"] for event in m["events"]))


def practice_branches(score: dict, part: str | None = None) -> list[tuple[int, str]]:
    """Label the selected vocal part without assuming a register or a staff order."""
    part = part if part is not None else score.get("part", "part")
    if not isinstance(part, str) or not part.strip():
        raise ValueError("part must be a nonempty vocal-part name")
    names = score.get("branch_names")
    if names is not None:
        if (not isinstance(names, list) or len(names) not in (1, 2)
                or any(not isinstance(name, str) or not name.strip() for name in names)):
            raise ValueError("branch_names must contain one or two nonempty names")
        if has_divisi(score) and len(names) != 2:
            raise ValueError("A divisi part needs two branch_names")
    else:
        names = [part + "1", part + "2"] if has_divisi(score) else [part]
    labels = [re.sub(r"[^\w-]+", "-", name.strip().lower()).strip("-_") for name in names]
    if any(not label for label in labels) or len(set(labels)) != len(labels):
        raise ValueError("Part/branch names must yield distinct nonempty filenames")
    return list(enumerate(labels))


def divisi_decision(score: dict, requested: str = "auto") -> dict:
    """Use a disclosed practice heuristic; explicit delivery choices take priority."""
    if requested not in ("auto", "combined", "separate"):
        raise ValueError("divisi_mode must be auto, combined or separate")
    if not has_divisi(score):
        return {"mode": "single", "reason": "No two-branch notation"}
    by_number = {m["number"]: m for m in score["measures"]}
    total = different = 0.0
    run = longest_run = 0
    independent_ties = False
    for number in score["performance_order"]:
        measure_differs = False
        for event in by_number[number]["events"]:
            beats = event["beats"]
            total += beats
            tie_differs = any(branch_value(event, flag, 0) != branch_value(event, flag, 1)
                              for flag in ("tie_to_next", "tie_from_prev"))
            differs = event_pitch(event, 0) != event_pitch(event, 1) or tie_differs
            if differs:
                different += beats
                measure_differs = True
            independent_ties |= tie_differs
        run = run + 1 if measure_differs else 0
        longest_run = max(longest_run, run)
    fraction = different / total
    if requested == "auto":
        mode = "combined" if fraction <= .10 and longest_run <= 4 and not independent_ties else "separate"
        reason = ("Sparse shared-rhythm divisi" if mode == "combined"
                  else "Substantial, sustained or rhythmically independent divisi")
    else:
        mode, reason = requested, "Explicit delivery choice"
    return {"mode": mode, "reason": reason, "different_beat_fraction": round(fraction, 6),
            "longest_divisi_run_measures": longest_run, "independent_ties": independent_ties}


def combine_branches(streams: list[list[dict]]) -> list[dict]:
    """Mix branch notes while sounding a shared unison strike only once."""
    unique = {}
    for channel, events in enumerate(streams):
        for original in events:
            event = dict(original, channel=channel)
            key = (round(event["start"] * SAMPLE_RATE), event["midi"],
                   event.get("sound"), bool(event.get("unpitched")), bool(event.get("staccato")))
            previous = unique.get(key)
            if previous is None or event["seconds"] > previous["seconds"]:
                unique[key] = event
    return sorted(unique.values(), key=lambda e: (e["start"], e["channel"]))


def main() -> None:
    parser = argparse.ArgumentParser(description="Render choir piano practice; combine sparse divisi or export separate branches.")
    parser.add_argument("json_path", type=Path)
    parser.add_argument("--out-dir", type=Path)
    parser.add_argument("--stem")
    parser.add_argument("--part", help="Selected vocal-part label (default: JSON part, or 'part')")
    parser.add_argument("--divisi-mode", choices=("auto", "combined", "separate"),
                        help="Divisi delivery (default: JSON divisi_mode, or auto)")
    parser.add_argument("--slow-ratio", type=float)
    parser.add_argument("--no-slow", action="store_true")
    args = parser.parse_args()
    if args.slow_ratio is not None and not 0.25 <= args.slow_ratio < 1.0:
        raise ValueError("--slow-ratio must be in [0.25, 1.0)")
    score = normalize_score(json.loads(args.json_path.read_text(encoding="utf-8-sig")))
    out_dir = args.out_dir or args.json_path.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = args.stem or re.sub(r"[^a-z0-9]+", "-", args.json_path.stem.lower()).strip("-") or "score"
    branches = practice_branches(score, args.part)
    decision = divisi_decision(score, args.divisi_mode or score.get("divisi_mode", "auto"))
    if decision["mode"] == "combined":
        part = args.part if args.part is not None else score.get("part", "part")
        label = re.sub(r"[^\w-]+", "-", part.strip().lower()).strip("-_")
        if not label:
            raise ValueError("part must yield a nonempty combined filename")
        branches = [(None, label)]
    created = []
    prepared = []
    for branch, label in branches:
        speeds = [(1.0, "original")]
        if args.slow_ratio is not None and not args.no_slow:
            speeds.append((args.slow_ratio, f"slow-{round(args.slow_ratio*100)}pct"))
        for ratio, suffix in speeds:
            if branch is None:
                events = combine_branches([merge_ties(flatten(score, b, ratio)) for b in (0, 1)])
            else:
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
    table.extend(["", "Divisi delivery: " + json.dumps(decision, ensure_ascii=False)])
    table.extend(["", "WAV piano: Salamander Grand Piano V3 recordings by Alexander Holm "
                  "(CC BY 3.0, @audio-samples/piano-velocity8), decoded to 48 kHz stereo PCM "
                  "and repitched from the nearest sampled key. Focused near-field image plus "
                  "a -25.5 dB real-room ambience from EchoThief's Steinman Foundation "
                  "Recording Suite. See the skill's assets/LICENSE.txt."])
    table_path = out_dir / f"{stem}-measures.md"
    table_path.write_text("\n".join(table)+"\n", encoding="utf-8")
    created.append(str(table_path))
    print(json.dumps({"created": created, "divisi": decision}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
