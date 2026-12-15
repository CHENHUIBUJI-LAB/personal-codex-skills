"""Score-local gain envelopes and original procedural sounds (no recorded assets)."""

import numpy as np

LEVELS = dict(ppp=-10, pp=-7, p=-4, mp=-2, mf=0, f=3, ff=5, fff=7)
SOUNDS = {"spoken": "spoken", "shaker": "shaker", "step": "stomp", "stomp": "stomp", "clap": "clap", "wind": "wind", "breath": "breath"}


def noise_voice(kind, duration, rate, seed):
    kind = SOUNDS[kind]
    length = min(duration, {"clap": 0.163, "stomp": 0.235}.get(kind, duration))
    if kind in ("spoken", "shaker"):
        length = min(duration * .85, .15 if kind == "spoken" else .21)
        if duration > .55:
            length = duration * .84
    n = max(1, round(length * rate))
    t = np.arange(n) / rate
    rng = np.random.default_rng(seed)
    freq = np.fft.rfftfreq(n, 1 / rate)
    spectrum = np.fft.rfft(rng.standard_normal(n))

    def band(low, high):
        mask = np.minimum(1, freq / low) ** 2 * np.minimum(1, high / np.maximum(freq, 1)) ** 3
        signal = np.fft.irfft(spectrum * mask, n=n)
        return signal / max(np.std(signal), 1e-8)

    if kind in ("spoken", "shaker"):
        # A short cabasa scrape has a lower grain band than a loose shaker.
        grains = np.zeros(n)
        for at in np.cumsum(rng.uniform(.002, .006, int(length * 500) + 1)):
            start = round(at * rate)
            if start >= n:
                break
            grains[start] = rng.uniform(.4, 1.)
        grains[0] = 1.
        grain = np.convolve(grains, np.exp(-np.arange(round(.006 * rate)) / (.0015 * rate)))[:n]
        friction = band(1150, 3100) if kind == "spoken" else band(4700, 9500)
        decay = 2.5 if kind == "spoken" else 3.5
        sound = friction * (.38 + grain) * np.minimum(1, t / .002) * np.exp(-decay*t/length)
    elif kind == "clap":
        env = np.zeros(n)
        for delay, weight in [(0, 1), (0.008, 0.86), (0.014, 0.53), (0.021, 0.38)]:
            u = np.maximum(0, t - delay)
            env += weight * np.minimum(1, u / 0.00075) * np.exp(-75 * u)
        sound = band(1350, 6250) * env
    elif kind == "stomp":
        sound = band(80, 210) * np.exp(-20 * t) + 0.32 * band(300, 1600) * np.exp(-79 * t)
        sound *= np.minimum(1, t / 0.0014)
    else:
        sound = band(450, 2400) if kind == "wind" else band(1100, 4700)
        sound *= np.sin(np.linspace(0, np.pi, n)) ** 0.89 * (0.88 + 0.1 * np.cos(t * 7))
    sound *= np.minimum(1, t[::-1] / 0.012)
    return sound * (0.32 if kind in ("clap", "stomp", "spoken", "shaker") else 0.16) / max(1e-8, np.max(abs(sound)))


def attach_dynamics(events, spans, branch, locate):
    """Resolve printed marks separately per part/branch before ties are merged."""
    marks = []
    for e in events:
        mark = e.get("dynamic")
        if mark in LEVELS and (not marks or marks[-1][1] != LEVELS[mark]):
            marks.append((e["start"], LEVELS[mark]))
    ramps = []
    for span in spans:
        if span.get("branch", branch) not in (0, 1):
            raise ValueError("Hairpin branch must be 0 or 1")
        if span.get("branch", branch) != branch:
            continue
        left, right = (locate(*span[key]) for key in ("start", "end"))
        if right <= left or (ramps and left < ramps[-1][1]):
            raise ValueError("Order and separate hairpins on each performed branch")
        if any(left + 1e-8 < t < right - 1e-8 for t, _ in marks):
            raise ValueError("Split the hairpin at the intervening dynamic")
        initial = next((db for t, db in reversed(marks) if t <= left + 1e-8), None)
        explicit = span.get("target")
        endpoint = next((db for t, db in marks if abs(t - right) < 1e-7), None)
        target = LEVELS[explicit] if explicit else endpoint
        if endpoint is not None and target != endpoint:
            raise ValueError("Hairpin target conflicts with the written endpoint")
        if endpoint is None:
            # A printed wedge can end in the white space before its destination.
            following = next(
                (
                    e
                    for e in events
                    if e["start"] >= right - 1e-7 and (e["midi"] is not None or e.get("sound"))
                ),
                None,
            )
            if following is not None and following["start"] - right <= 60 / following["tempo_bpm"]:
                next_level = next((db for t, db in marks if t == following["start"]), None)
                if next_level is not None and target in (None, next_level):
                    # Hold the endpoint on the same sustained note until its next attack.
                    endpoint = target = next_level
                    marks.append((right, target))
                    marks.sort()
        sign = {"cresc": 1, "dim": -1}[span["direction"]]
        if initial is None:
            initial = 0
            if target is not None and sign * target <= 0:
                raise ValueError("Supply the preceding dynamic for this excerpt")
        if target is None:
            target = initial + 2 * sign
        if (target - initial) * sign <= 0:
            raise ValueError(
                "Check conflicting hairpin endpoints or supply the printed starting dynamic"
            )
        ramps.append((left, right, initial, target, endpoint))
    if marks or ramps:
        for e in events:
            e["expression"] = marks, ramps


def gain(event, times, practice=False):
    if "expression" not in event:
        return 1.0
    marks, ramps = event["expression"]
    t = np.asarray(times)
    db = np.zeros_like(t, dtype=float)
    for at, level in marks:
        if at > t.flat[-1] + 1e-8:
            break
        # Sustain transitions are smoothed, piano attacks take the mark immediately.
        if at <= t.flat[0] - .015:
            db.fill(level)
        elif t.ndim and at > event["start"] + 1e-8:
            db += (level - db) * np.clip((t - at) / 0.015, 0, 1)
        else:
            db = np.where(t >= at - 1e-8, level, db)
    for left, right, initial, target, endpoint in ramps:
        if right < t.flat[0] or left > t.flat[-1]:
            continue
        slope = (t - left) / (right - left)
        curve = initial + (target - initial) * slope
        if t.ndim:
            # Return to the underlying marking inside the printed span only.
            after = initial if endpoint is None else endpoint
            fade = np.clip((right - t) / min(0.045, (right - left) / 4), 0, 1)
            curve = after + (curve - after) * fade
            if after != initial:
                db = np.where((t >= right) & (t < right + 0.015), after, db)
        db = np.where((t >= left) & (t < right), curve, db)
    return 10 ** (db * (0.5 if practice else 1.0) / 20)
