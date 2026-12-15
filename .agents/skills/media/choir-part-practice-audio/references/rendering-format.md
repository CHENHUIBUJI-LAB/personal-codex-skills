# Bundled practice renderer

Both `render_practice_pack.py` and `render_variable_practice.py` use the same engine. Python 3.10+ and NumPy are required. PDF rendering is a separate source-inspection step, not optical recognition performed by this engine.

## Score JSON

```json
{
  "title": "Practice example",
  "part": "soprano",
  "tempo_bpm": 60,
  "time_signature": "4/4",
  "tuning_a4_hz": 440,
  "temperament": "12tet",
  "performance_order": [1, 2],
  "measures": [
    {
      "number": 1,
      "events": [
        {"note": "F3", "beats": 3, "tie_to_next": true},
        {"note": "F3", "beats": 1}
      ]
    },
    {
      "number": 2,
      "tempo_bpm": 60,
      "tempo_end_bpm": 50,
      "events": [
        {"note": "G3", "beats": 1, "slur_to_next": true},
        {"note": "A3", "beats": 1},
        {"note": "rest", "beats": 2}
      ]
    }
  ]
}
```

This is a format example, not score-reading evidence. For an actual score, embed the validated `state_spans` too. The state ledger still requires its separate validator; renderer checks cannot establish that a visually read key signature is correct.

- `number` is a unique printed/sequential measure identifier. `printed_measure` may retain a display label. Measures may also be bare event lists, which receive 1-based identifiers.
- `part` names the already-selected vocal part, for example `soprano`, `alto`, `tenor`, `bass` or a localized score label. `--part` overrides this overall label. Without divisi it is used in output filenames; an unspecified label falls back to `part`, never `bass`.
- `branch_names: ["S1", "S2"]` names the two source subparts. In separate mode filenames use these names; otherwise automatic names are `soprano1` and `soprano2`. Combined mode uses the overall `part` label. A one-branch score needs no `branch_names`. Labels must yield distinct nonempty filenames; non-Latin labels are supported.
- `divisi_mode` or CLI `--divisi-mode` accepts `auto` (default), `combined` or `separate`; CLI overrides JSON. Auto combines when differing events occupy at most 10% of performed quarter-note beats, no differing run exceeds four consecutive measures, and branch-specific tie flags do not indicate independent held-note rhythms. Pitch/rest differences count as divergence, including repeat expansion. These are disclosed practice heuristics, not universal musical rules; use an explicit mode when the user's choice or the score's phrasing warrants it. The printed result and measure table record the selected mode, reason and metrics.
- `time_signature` is required at score/measure level or through an active `state_spans[].meter`. Measure changes persist in printed order. A genuinely short pickup or final bar needs `allow_incomplete: true`; this does not permit an overfull bar.
- `note` is an already-resolved sounding pitch such as `F3`, `Bb2`, or `C#4`, or `rest`. The renderer does not apply key signatures again. `x` alone retains the legacy short cue. Use the named sound fields below for written effects.
- `beats` uses quarter-note units. Alternatively, `duration` accepts whole, half, quarter, eighth, sixteenth, thirty-second and dotted-/double-dotted- prefixes. Tuplets can be expressed as fractional quarter durations such as `0.3333333333333333`.
- `notes: ["G3", "E3"]` represents two branches in fixed source-defined order. Use `rest` for a silent branch. A scalar `note` or one-item `notes` means unison. Separate delivery writes complete versions of both lines; combined delivery retains both pitches in one polyphonic WAV/MIDI and deduplicates shared strikes. For independent rhythms, subdivide the common event grid and tie sustained branch notes. More than two branches needs an adapter or another engine.
- `tie_to_next` or `tie_from_prev` marks an explicit same-pitch tie; either endpoint is sufficient. The other endpoint is inferred and checked. `tie: "start" / "continue" / "stop"` is also accepted.
- `slur_to_next` / `slur_from_prev`, or `slur: "start" / "continue" / "stop"`, connect successive events without merging repeated pitches. With boolean slur flags, mark every internal edge of a phrase arc, not just its outer endpoints.
- Boolean tie/slur/staccato flags may be scalar, two-item arrays, or objects keyed `"0"` and `"1"` for branches. `staccato: true` uses a disclosed 55% gate; mixed staccato-plus-slur articulation needs an adapter.
- `fermata_factor` stretches the event's playback duration, not its written measure total. `fermata: true` uses the score-level factor, default 1.55. Document that default as an interpretation.
- `tempo_bpm` and `tempo_end_bpm` define a constant or beat-linear tempo within one measure. Tempo carries forward through the printed score; each repeated measure restores that resolved printed tempo. For within-bar changes use reviewed `clock_points` as described in the video guide.
- `performance_order` expands repeats or cuts by listing existing measure identifiers in playback order. It defaults to printed order. Ties and slurs are checked across the resulting performed sequence; do not silently continue a connector across a cut.
- `uncertain` prevents rendering. The recognized unsupported playback fields (such as `tempo_changes`, `swing`, `transpose`, `grace`, `tremolo`) raise an error. Do not invent new playback keys: implement or route unsupported features before using them.
- This engine renders A4=440 Hz, twelve-tone equal temperament. A different `tuning_a4_hz` or `temperament` is rejected, not silently approximated.

## Outputs and timing

The engine writes original WAV and MIDI plus one shared measure table. The following two-speed example requires `--slow-ratio .75`. Keep the source JSON beside them. Both speeds preserve pitch. Separate delivery for `branch_names: ["S1", "S2"]` creates `s1-original.wav`, `s1-slow-75pct.wav`, `s1.mid` and corresponding `s2` files; combined delivery for `part: "soprano"` creates `soprano-original.wav`, `soprano-slow-75pct.wav` and `soprano.mid`, all prefixed by the input stem. WAV uses 48 kHz stereo 16-bit PCM and a 0.12-second file tail; initial and internal written rests are retained.

WAV uses `assets/salamander-piano-v8-stereo.npz`: real Yamaha C5 recordings from Salamander Grand Piano V3 by Alexander Holm (CC BY 3.0, distributed as `@audio-samples/piano-velocity8`). The single-strength bank contains 30 keys from A0 through C8 as 48 kHz stereo; playback repitches the nearest recorded key, with no synthesized-piano fallback. The natural hammer attack, string resonance and decay are retained; true ties have one strike. A 1 ms attack guard and a 36–48 ms damping tail preserve practice articulation without mechanical key-release samples. The stereo image is narrowed to width 0.55, then `assets/steinman-recording-suite-ir.wav` supplies a restrained real-room ambience at a disclosed −25.5 dB. The direct portion of the impulse and energy outside 90–10,000 Hz are removed before convolution. Before adding ambience, the dry mix is normalized to approximately 0.148 RMS; the final mix is limited below 0.95 peak. Sample tuning retains the instrument's small deviations and inharmonicity; twelve-tone/A4=440 specifies the target note mapping, not a claim that every recorded partial is mathematically exact. Include the credit from `assets/LICENSE.txt` in the existing audit. Runtime still requires only NumPy, with no network access, SoundFont engine or audio decoder needed. Missing/corrupt sample or impulse data is an error. MIDI explicitly selects General MIDI program 0 (Acoustic Grand Piano); its exact sound depends on the player's piano bank.

MIDI is intended for playback: an absolute-time performance is encoded at fixed 120 BPM with 480 ticks/quarter, giving at most about 0.52 ms rounding per timestamp. It preserves repeats, fermata stretching and gradual-tempo timing, including rests. Combined divisi uses separate piano channels where necessary so one branch's note-off does not cut off the other. The editable notation, beat units and original tempo map remain in JSON; do not use the MIDI's displayed 120 BPM as the score tempo. WAV's short articulation release and synthesizer-specific MIDI timbre need not sound identical.

Ordinary notes use a fixed 18 ms separation with a short release, rather than shortening long notes by a percentage. Slurred boundaries overlap by 15 ms; true ties have one attack. These are disclosed practice-rendering choices, not replacements for source-specific articulation.

## Written sounds and expression

Use `{"note":"x","sound":"clap","beats":0.5}` only for a verified sound instruction. Available names are `clap`, `stomp`, `wind`, `breath`, `shaker` and `spoken` (short cabasa for rhythmic speech). Keep the original syllables on the staff. Use `accent: true` for printed accents. The renderer also reads `kind` with those names and `step` for a stomp. Encode one event per continuous breath gesture, give the exact notated duration and use rests elsewhere. Confirm the legend for crossed heads. Set `loc` in MEI staff steps for the printed location when necessary. No pitch is assigned. See [sound provenance](../assets/LICENSE.txt). MIDI is a timing aid. Assess the synthesized effects and dynamics in PCM or decoded media.

Place `dynamic` on the onset of the printed mark (`ppp`, `pp`, `p`, `mp`, `mf`, `f`, `ff`, `fff`, `fp`). Branch arrays follow the existing zero-based convention. Each part file owns its `hairpins` array, sorted in performed order. For example:

```json
{"hairpins":[{"start":[2,1.5],"end":[3,0],"direction":"cresc","branch":0}]}
```

Pairs are one-based **performed occurrence** and zero-based quarter offset. Expand repeated spans individually. `branch` omitted means the whole staff. Use `dim` for diminuendo. Split at intervening marks. Confirm which following dynamic belongs to the wedge. A mark on the endpoint or next sounding attack within a quarter supplies the destination. For a separately printed destination supply `target` explicitly. Transcribe the destination dynamic at its actual onset. Without a destination, move 3 + 2.25 × √(quarter-note units) dB, capped at 11 dB, and carry the result forward. Encode `fp` on its own staff at the actual onset, including a tied continuation. It attacks forte, drops to piano within 140 ms and then starts any coincident outgoing wedge. An incoming crescendo already at forte adds up to 4 dB before that drop. Practice mixes retain 90% of the dB range. Piano, flute and continuous noise use sample-wise gain over merged ties or a single gesture. During sustained crescendos, support piano decay using 200 ms energy windows with up to 25 dB compensation. Check the marked stem against its neighbor before common mix normalization.
