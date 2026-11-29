"""Small offline regressions for playback bugs; not a score-to-WAV delivery gate."""
from __future__ import annotations

import copy
import json
import math
import os
import struct
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

import render_variable_practice as render
import select_delivery_check_measures as selector


def score(*events, **extra):
    return dict(tempo_bpm=60, time_signature="4/4",
                measures=[dict(number=i, events=[event]) for i, event in enumerate(events, 1)],
                **extra)


def rejects(data):
    try:
        render.merge_ties(render.flatten(data, 0, 1))
    except (ValueError, TypeError):
        return
    raise AssertionError("Invalid score was accepted")


def read_midi(path):
    """Independent SMF decoder for this export's actual tempo and note timestamps."""
    data = path.read_bytes()
    ppq = struct.unpack(">H", data[12:14])[0]
    assert data[14:18] == b"MTrk"
    pos, tick, seconds, tempo = 22, 0, 0.0, 500000
    notes, programs = [], []
    while pos < len(data):
        delta = 0
        while True:
            byte = data[pos]
            pos += 1
            delta = (delta << 7) | (byte & 127)
            if byte < 128:
                break
        tick += delta
        seconds += delta / ppq * tempo / 1e6
        status = data[pos]
        pos += 1
        if status == 255:
            kind, length = data[pos:pos+2]
            pos += 2
            payload = data[pos:pos+length]
            pos += length
            if kind == 81:
                tempo = int.from_bytes(payload, "big")
            elif kind == 47:
                assert programs and all(p == 0 for p in programs), "MIDI must select Acoustic Grand Piano"
                return notes, seconds
        elif status & 0xF0 == 192:
            programs.append(data[pos])
            pos += 1
        else:
            pitch, velocity = data[pos:pos+2]
            pos += 2
            assert status & 0xF0 in (128, 144)
            notes.append((status & 0xF0 == 144 and velocity > 0, pitch, seconds))
    raise AssertionError("Missing MIDI end-of-track")


def pcm(path):
    with wave.open(str(path), "rb") as file:
        assert file.getnchannels() == 2
        audio = np.frombuffer(file.readframes(file.getnframes()), dtype="<i2").astype(float)/32768
        return audio.reshape(-1, 2).mean(axis=1), file.getframerate()


def main():
    tied = score({"note": "F3", "beats": 4, "tie_to_next": True},
                 {"note": "F3", "beats": 4})
    merged = render.merge_ties(render.flatten(tied, 0, 1))
    assert len(merged) == 1 and merged[0]["seconds"] == 8
    incoming = copy.deepcopy(tied)
    del incoming["measures"][0]["events"][0]["tie_to_next"]
    incoming["measures"][1]["events"][0]["tie_from_prev"] = True
    assert len(render.merge_ties(render.flatten(incoming, 0, 1))) == 1
    bad = copy.deepcopy(tied)
    bad["measures"][1]["events"][0]["note"] = "G3"
    rejects(bad)
    bad["measures"][1]["events"][0]["note"] = "rest"
    rejects(bad)
    rejects(score({"note": "F3", "beats": 4, "tie_to_next": True}))
    rejects(score({"note": "F3", "beats": 4, "tie_from_prev": True}))
    for beats in (3, 5, 0, -1, float("nan")):
        rejects(score({"note": "F3", "beats": beats}))
    for bpm in (0, -10, float("nan")):
        bad = score({"note": "F3", "beats": 4})
        bad["tempo_bpm"] = bpm
        rejects(bad)
    rejects(score({"notes": ["F3", "G3", "A3"], "beats": 4}))
    rejects(score({"note": "F3", "beats": 4, "grace": True}))
    rejects(score({"note": "F3", "beats": 4, "tempo_bpm": 40}))
    rejects(score({"note": "F3", "beats": 4, "uncertain": "octave unreadable"}))
    bad = score({"note": "F3", "beats": 4}, tuning_a4_hz=442)
    rejects(bad)

    partial = score({"note": "F3", "duration": "quarter"})
    partial["measures"][0]["allow_incomplete"] = True
    assert render.flatten(partial, 0, 1)[0]["seconds"] == 1
    partial["measures"][0]["events"][0] = {"note": "F3", "beats": 5}
    rejects(partial)
    meters = score({"note": "F3", "beats": 4}, {"note": "G3", "beats": 3})
    meters["measures"][1]["time_signature"] = "3/4"
    assert sum(e["seconds"] for e in render.flatten(meters, 0, 1)) == 7
    short_form = {"tempo_bpm": 60, "time_signature": "4/4",
                  "measures": [[{"note": "F3", "duration": "whole"}]]}
    assert render.flatten(short_form, 0, 1)[0]["seconds"] == 4

    slurred = score({"note": "F3", "beats": 4, "slur_to_next": True},
                    {"note": "F3", "beats": 4})
    slur_events = render.merge_ties(render.flatten(slurred, 0, 1))
    assert len(slur_events) == 2 and slur_events[1]["slur_from_prev"]
    divisi = score({"notes": ["F3", "rest"], "beats": 4, "tie_to_next": [True, False]},
                   {"notes": ["F3", "rest"], "beats": 4})
    assert len(render.merge_ties(render.flatten(divisi, 0, 1))) == 1
    assert all(e["midi"] is None for e in render.flatten(divisi, 1, 1))
    for part in ("soprano", "alto", "tenor", "bass", "女高音"):
        solo = score({"note": "C4", "beats": 4}, part=part)
        assert render.practice_branches(solo) == [(0, part)]
        split = copy.deepcopy(divisi)
        split["part"] = part
        assert render.practice_branches(split) == [(0, part+"1"), (1, part+"2")]
    named = dict(divisi, part="alto", branch_names=["A1", "A2"])
    assert render.practice_branches(named) == [(0, "a1"), (1, "a2")]
    assert render.practice_branches(solo, "tenor") == [(0, "tenor")]
    for names in (["A1"], ["A1", "A1"], ["", "A2"]):
        try:
            render.practice_branches(dict(divisi, branch_names=names))
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid branch labels were accepted")
    transitions = {"tempo_bpm": 60, "time_signature": "4/4", "part": "soprano",
                   "measures": [{"events": [{"note": "C5", "beats": 1},
                                             {"notes": ["E5", "C5"], "beats": 1},
                                             {"notes": ["rest", "G4"], "beats": 1},
                                             {"note": "D5", "beats": 1}]}]}
    assert [e["midi"] for e in render.flatten(transitions, 0, 1)] == [72, 76, None, 74]
    assert [e["midi"] for e in render.flatten(transitions, 1, 1)] == [72, 72, 67, 74]
    sparse = score(*[{"note": "C4", "beats": 4} for _ in range(4)], part="alto")
    sparse["tempo_bpm"] = 120
    sparse["measures"][1]["events"] = [{"notes": ["C4", "E4"], "beats": .5},
                                         {"note": "C4", "beats": 3.5}]
    normalized_sparse = render.normalize_score(sparse)
    assert render.divisi_decision(normalized_sparse)["mode"] == "combined"
    assert render.divisi_decision(render.normalize_score(divisi))["mode"] == "separate"
    assert render.divisi_decision(normalized_sparse, "separate")["mode"] == "separate"
    assert render.divisi_decision(render.normalize_score(divisi), "combined")["mode"] == "combined"

    repeated = score({"note": "rest", "beats": 4}, {"note": "F3", "beats": 4},
                     performance_order=[1, 2, 1, 2, 1])
    repeat_events = render.flatten(repeated, 0, 1)
    assert [e["measure"] for e in repeat_events] == [1, 2, 1, 2, 1]
    tempos = score({"note": "F3", "beats": 4}, {"note": "G3", "beats": 4},
                   {"note": "A3", "beats": 4}, performance_order=[1, 2, 3, 1])
    tempos["tempo_bpm"] = 120
    tempos["measures"][1]["tempo_bpm"] = 60
    assert [e["seconds"] for e in render.flatten(tempos, 0, 1)] == [2, 4, 4, 2]

    with tempfile.TemporaryDirectory(prefix="choir-regression-") as temporary:
        root = Path(temporary)
        assert render.SAMPLE_RATE == 48000
        piano_stereo = render.piano_note(60, 3)
        assert piano_stereo.ndim == 2 and piano_stereo.shape[1] == 2
        assert not np.array_equal(piano_stereo[:, 0], piano_stereo[:, 1])
        piano = piano_stereo.mean(axis=1)
        bank_path = (Path(render.__file__).resolve().parent.parent
                     / "assets" / "salamander-piano-v8-stereo.npz")
        with np.load(bank_path, allow_pickle=False) as bank:
            recorded = bank["m60"].astype(float).mean(axis=1) / 32768
            section = slice(round(.05 * render.SAMPLE_RATE), round(.25 * render.SAMPLE_RATE))
            assert np.corrcoef(piano[section], recorded[section])[0, 1] > .995, \
                "Piano playback must use the bundled acoustic recording"
        early = np.sqrt(np.mean(piano[round(.05*render.SAMPLE_RATE):round(.25*render.SAMPLE_RATE)]**2))
        late = np.sqrt(np.mean(piano[round(2.5*render.SAMPLE_RATE):round(2.8*render.SAMPLE_RATE)]**2))
        assert 0 < late < early * .55, "Piano notes must naturally decay rather than sustain like an organ"
        impulse = render.studio_impulse()
        assert len(impulse) > render.SAMPLE_RATE * .2 and np.sqrt(np.mean(impulse**2)) > 0

        source = root / "split.json"
        source.write_text(json.dumps(transitions), encoding="utf-8")
        output = subprocess.check_output(
            [sys.executable, str(Path(__file__).with_name("render_practice_pack.py")),
             str(source), "--out-dir", str(root/"pack"), "--part", "女高音", "--stem", "demo"],
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        ).decode("utf-8")
        paths = [Path(p) for p in json.loads(output)["created"]]
        expected_names = {f"demo-女高音{branch}-{speed}.wav" for branch in (1, 2)
                          for speed in ("original", "slow-75pct")}
        expected_names.update({"demo-女高音1.mid", "demo-女高音2.mid", "demo-measures.md"})
        assert {p.name for p in paths} == expected_names and all(p.is_file() for p in paths)
        first_audio, rate = pcm(root/"pack"/"demo-女高音1-original.wav")
        second_audio, _ = pcm(root/"pack"/"demo-女高音2-original.wav")
        first_rest = first_audio[round(2.10*rate):round(2.90*rate)]
        second_note = second_audio[round(2.10*rate):round(2.90*rate)]
        assert np.sqrt(np.mean(first_rest**2)) < np.sqrt(np.mean(second_note**2)) * .25
        for branch, pitches in ((1, [72, 76, 74]), (2, [72, 72, 67, 74])):
            notes, _ = read_midi(root/"pack"/f"demo-女高音{branch}.mid")
            assert [n[1] for n in notes if n[0]] == pitches

        source.write_text(json.dumps(sparse), encoding="utf-8")
        output = subprocess.check_output(
            [sys.executable, str(Path(__file__).with_name("render_practice_pack.py")),
             str(source), "--out-dir", str(root/"combined"), "--stem", "sparse", "--no-slow"],
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        ).decode("utf-8")
        result = json.loads(output)
        assert result["divisi"]["mode"] == "combined"
        assert {Path(p).name for p in result["created"]} == {
            "sparse-alto-original.wav", "sparse-alto.mid", "sparse-measures.md"}
        notes, end = read_midi(root/"combined"/"sparse-alto.mid")
        assert [n[1] for n in notes if n[0] and n[2] == 2] == [60, 64]
        assert sum(n[0] and n[2] == 0 for n in notes) == 1, "Unison must not double"
        assert end == 8
        audio, rate = pcm(root/"combined"/"sparse-alto-original.wav")
        segment = audio[round(2.03*rate):round(2.22*rate)]
        spectrum = abs(np.fft.rfft(segment*np.hanning(len(segment)), 262144))
        for frequency in (261.625565, 329.627557):
            index = round(frequency*262144/rate)
            assert spectrum[index] > max(spectrum)*.2, "Both chord pitches must be audible"

        render.render_wav(merged, root/"tie.wav")
        audio, rate = pcm(root/"tie.wav")
        assert abs(len(audio)/rate - 8.12) <= 1/rate
        center = audio[int(3.98*rate):int(4.02*rate)]
        # A real piano decays substantially by four seconds; check continuity,
        # not the sustained loudness of the previous oscillator implementation.
        assert np.sqrt(np.mean(center**2)) > .001
        render.render_wav(slur_events, root/"slur.wav")
        audio, rate = pcm(root/"slur.wav")
        for time in (3.98, 3.99, 4.0, 4.01):
            window = audio[round(time*rate):round((time+.005)*rate)]
            assert np.sqrt(np.mean(window**2)) > .001

        render.render_midi(repeat_events, root/"repeat.mid")
        notes, end = read_midi(root/"repeat.mid")
        assert [n[2] for n in notes if n[0]] == [4, 12]
        assert end == 20
        render.render_midi(merged, root/"tie.mid")
        notes, end = read_midi(root/"tie.mid")
        assert sum(n[0] for n in notes) == 1 and end == 8

        ramp = score({"note": "F3", "beats": 4})
        ramp["measures"][0]["tempo_end_bpm"] = 120
        for ratio in (1, .75):
            events = render.flatten(ramp, 0, ratio)
            expected = 4*math.log(2)/ratio
            assert abs(events[0]["seconds"]-expected) < 1e-10
            render.render_midi(events, root/"ramp.mid")
            notes, end = read_midi(root/"ramp.mid")
            assert abs(end-expected) <= 1/960
            render.render_wav(events, root/"ramp.wav")
            audio, rate = pcm(root/"ramp.wav")
            assert abs(len(audio)/rate-(expected+.12)) <= 1/rate
            segment = audio[int(.2*rate):int(.7*rate)]
            size = 262144
            spectrum = abs(np.fft.rfft(segment*np.hanning(len(segment)), size))
            # A piano's second partial can exceed its fundamental.
            low, high = round(170*size/rate), round(180*size/rate)
            index = low + np.argmax(spectrum[low:high])
            frequency = index*rate/size
            assert spectrum[index] > max(spectrum)*.02
            assert abs(1200*math.log2(frequency/174.6141)) < 20, "Sampled piano must retain the correct pitch"

    sample = score(*[{"note": "F3", "beats": 4} for _ in range(16)])
    first = selector.selection_plan(sample, 1)
    changed = copy.deepcopy(sample)
    changed.update(title="Different title", source="another computer", audit="wording only")
    assert first == selector.selection_plan(changed, 1)
    unused = next(m["number"] for m in sample["measures"] if m["number"] not in first["measures"])
    forced = selector.selection_plan(sample, 1, unused)
    assert len(forced["measures"]) == 5 and unused in forced["measures"]
    assert forced["replacement"]["from"] not in forced["measures"]
    assert forced["replacement"]["to"] == unused
    print("PASS: ties/slurs, long-note endings, rests, repeats, tempo inheritance, MIDI/WAV timing,")
    print("      slow-speed pitch, meter/input rejection, named choir parts, divisi/unison/rest outputs,")
    print("      sparse combined divisi/chord pitches, explicit delivery overrides, unison deduplication,")
    print("      48 kHz stereo sampled-piano playback/decay, studio ambience and MIDI program.")
    print("These are renderer regressions, not evidence that any new score was transcribed correctly.")


if __name__ == "__main__":
    main()
