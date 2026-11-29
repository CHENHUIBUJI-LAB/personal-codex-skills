"""Small offline regressions for playback bugs; not a score-to-WAV delivery gate."""
from __future__ import annotations

import copy
import math
import struct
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
    notes = []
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
                return notes, seconds
        else:
            pitch, velocity = data[pos:pos+2]
            pos += 2
            assert status in (128, 144)
            notes.append((status == 144 and velocity > 0, pitch, seconds))
    raise AssertionError("Missing MIDI end-of-track")


def pcm(path):
    with wave.open(str(path), "rb") as file:
        assert file.getnchannels() == 1
        return (np.frombuffer(file.readframes(file.getnframes()), dtype="<i2").astype(float)/32768,
                file.getframerate())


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
        render.render_wav(merged, root/"tie.wav")
        audio, rate = pcm(root/"tie.wav")
        last_signal = (np.flatnonzero(audio)[-1]+1)/rate
        assert 7.97 < last_signal < 8
        center = audio[int(3.98*rate):int(4.02*rate)]
        assert np.sqrt(np.mean(center**2)) > .05
        render.render_wav(slur_events, root/"slur.wav")
        audio, rate = pcm(root/"slur.wav")
        for time in (3.98, 3.99, 4.0, 4.01):
            window = audio[round(time*rate):round((time+.005)*rate)]
            assert np.sqrt(np.mean(window**2)) > .01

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
            frequency = np.argmax(spectrum)*rate/size
            assert abs(frequency-174.6141) < .2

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
    print("      slow-speed pitch, meter/input rejection, divisi, stable sample and explicit replacement.")
    print("These are renderer regressions, not evidence that any new score was transcribed correctly.")


if __name__ == "__main__":
    main()
