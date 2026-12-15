"""Score-local gain envelopes and original procedural sounds (no recorded assets)."""

import numpy as np

LEVELS = dict(ppp=-12, pp=-9, p=-6, mp=-3, mf=0, f=4, ff=6, fff=8)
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


def attach_dynamics(events, spans, branch, locate, quarter_position=None):
    """Resolve printed marks separately per part/branch before ties are merged."""
    written = {e['start']: e['dynamic'] for e in events
               if e.get('dynamic') in LEVELS or e.get('dynamic') == 'fp'}
    marks = {t: LEVELS['f' if symbol == 'fp' else symbol] for t, symbol in written.items()}
    ramps = []
    intervals = []
    for span in spans:
        selected = span.get('branch', branch)
        if selected not in (0, 1):
            raise ValueError('Hairpin branch must be 0 or 1')
        if selected != branch:
            continue
        left, right = (locate(*span[key]) for key in ('start', 'end'))
        if right <= left or (intervals and left < intervals[-1][1] - 1e-8):
            raise ValueError('Order and separate hairpins on each performed branch')
        if any(left + 1e-8 < t < right - 1e-8 for t in written):
            raise ValueError('Split the hairpin at the intervening dynamic')
        intervals.append((left, right, span))

    # The attack and release of fp belong to the same sustained sound.
    releases = {}
    boundaries = sorted(set(written) | {t for a,b,_ in intervals for t in (a,b)})
    for i, at in enumerate(boundaries):
        if written.get(at) != 'fp':
            continue
        limit = boundaries[i+1] - at if i+1 < len(boundaries) else 1
        release = at + min(.14, limit * .35)
        releases[at] = release
        marks[release] = LEVELS['p']

    for index, (left, right, span) in enumerate(intervals):
        left = next((end for t,end in releases.items() if abs(t-left)<1e-8), left)
        previous = max((t for t in marks if t <= left + 1e-8), default=None)
        initial = marks.get(previous, 0)
        sign = {'cresc': 1, 'dim': -1}[span['direction']]
        endpoint = next((t for t in written if abs(t-right)<1e-8), None)
        explicit = span.get('target')
        target = LEVELS[explicit] if explicit else None
        if endpoint is None:
            following = next((e for e in events if e['start'] >= right and
                              (e.get('midi') is not None or e.get('sound'))), None)
            next_start = intervals[index+1][0] if index+1 < len(intervals) else float('inf')
            if following and following['start'] < next_start and following['start']-right <= 60/following['tempo_bpm']:
                at = following['start']
                if at in written and target in (None, marks[at]):
                    endpoint = at
        if quarter_position is None:
            quarters = (right-left) * 1.2
        else:
            quarters = quarter_position(*span['end']) - quarter_position(*span['start'])
        excursion = min(11., 3 + 2.25 * np.sqrt(max(0., quarters)))
        if endpoint is not None:
            if target is not None and target != marks[endpoint]:
                raise ValueError('Hairpin target conflicts with the written endpoint')
            target = marks[endpoint]
            if written[endpoint] == 'fp' and sign == 1 and initial >= target:
                target = initial + min(4., excursion / 2)
                marks[endpoint] = target
        if target is None:
            target = initial + excursion * sign
        if (target-initial)*sign <= 0:
            raise ValueError('Check conflicting hairpin endpoints or supply the printed starting dynamic')
        marks[right] = target
        ramps.append((left,right,initial,target))
    for at, release in releases.items():
        ramps.append((at,release,marks[at],LEVELS['p']))
    marks = sorted(marks.items())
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
    for left, right, initial, target in ramps:
        if right < t.flat[0] or left > t.flat[-1]:
            continue
        slope = (t - left) / (right - left)
        curve = initial + (target - initial) * slope
        if t.ndim:
            db = np.where((t >= right) & (t < right + 0.015), target, db)
        db = np.where((t >= left) & (t < right), curve, db)
    return 10 ** (db * (0.9 if practice else 1.0) / 20)


def piano_gain(event, samples, times, rate, practice=False):
    """Support a sustained crescendo using the recorded note's slow decay profile."""
    volume = gain(event, times, practice)
    if len(times) < .55 * rate or 'expression' not in event:
        return volume
    ramps = event['expression'][1]
    overlaps = [(max(left, times[0]), min(right, times[-1]))
                for left, right, start, end in ramps if end > start]
    active = [(a,b) for a,b in overlaps if b-a >= .35]
    if not active:
        return volume
    # Average across stereo channels and 200 ms to avoid following individual cycles.
    block = round(rate * .2)
    count = len(times) // block
    frames = samples[:count*block].reshape(count, -1)
    power = np.mean(frames**2, axis=1)
    levels = 10 * np.log10(np.maximum(power, 1e-12))
    centers = times[0] + (np.arange(count) + .5) * block / rate
    lift = np.zeros_like(times)
    for a,b in active:
        reference = np.interp(a, centers, levels)
        loss = np.maximum.accumulate(np.where(centers >= a, np.maximum(0, reference-levels), 0))
        # Limit both the slope and total boost. Hold through the natural release.
        support = np.interp(np.minimum(times,b), centers, loss)
        lift = np.maximum(lift, np.minimum(support, np.maximum(0, times-a)*14))
    return volume * 10 ** (np.minimum(lift, 25) / 20)
