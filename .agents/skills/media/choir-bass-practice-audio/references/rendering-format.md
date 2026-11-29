# Bundled practice renderer

Both `render_practice_pack.py` and `render_variable_practice.py` use the same engine. Python 3.10+ and NumPy are required. PDF rendering is a separate source-inspection step, not optical recognition performed by this engine.

## Score JSON

```json
{
  "title": "Practice example",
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
- `time_signature` is required at score/measure level or through an active `state_spans[].meter`. Measure changes persist in printed order. A genuinely short pickup or final bar needs `allow_incomplete: true`; this does not permit an overfull bar.
- `note` is an already-resolved sounding pitch such as `F3`, `Bb2`, or `C#4`, or `rest`. The renderer does not apply key signatures again. `x` represents an explicitly chosen unpitched click.
- `beats` uses quarter-note units. Alternatively, `duration` accepts whole, half, quarter, eighth, sixteenth, thirty-second and dotted-/double-dotted- prefixes. Tuplets can be expressed as fractional quarter durations such as `0.3333333333333333`.
- `notes: ["G3", "E3"]` selects two separately rendered branches in fixed source-defined order. Use `rest` for a silent branch. A scalar `note` or one-item `notes` means unison. More than two branches needs an adapter or another engine.
- `tie_to_next` or `tie_from_prev` marks an explicit same-pitch tie; either endpoint is sufficient. The other endpoint is inferred and checked. `tie: "start" / "continue" / "stop"` is also accepted.
- `slur_to_next` / `slur_from_prev`, or `slur: "start" / "continue" / "stop"`, connect successive events without merging repeated pitches. With boolean slur flags, mark every internal edge of a phrase arc, not just its outer endpoints.
- Boolean tie/slur/staccato flags may be scalar, two-item arrays, or objects keyed `"0"` and `"1"` for branches. `staccato: true` uses a disclosed 55% gate; mixed staccato-plus-slur articulation needs an adapter.
- `fermata_factor` stretches the event's playback duration, not its written measure total. `fermata: true` uses the score-level factor, default 1.55. Document that default as an interpretation.
- `tempo_bpm` and `tempo_end_bpm` define a constant or beat-linear tempo within one measure. Tempo carries forward through the printed score; each repeated measure restores that resolved printed tempo. Beat-local changes, context-dependent return tempos and other curves need an adapter.
- `performance_order` expands repeats or cuts by listing existing measure identifiers in playback order. It defaults to printed order. Ties and slurs are checked across the resulting performed sequence; do not silently continue a connector across a cut.
- `uncertain` prevents rendering. The recognized unsupported playback fields (such as `tempo_changes`, `swing`, `transpose`, `grace`, `tremolo`) raise an error. Do not invent new playback keys: implement or route unsupported features before using them.
- This engine renders A4=440 Hz, twelve-tone equal temperament. A different `tuning_a4_hz` or `temperament` is rejected, not silently approximated.

## Outputs and timing

The engine writes original and 75% WAV, original-speed MIDI, and a measure table. Keep the source JSON beside them. Both speeds preserve pitch. WAV uses 44.1 kHz mono 16-bit PCM and a 0.12-second file tail; initial and internal written rests are retained.

MIDI is intended for playback: an absolute-time performance is encoded at fixed 120 BPM with 480 ticks/quarter, giving at most about 0.52 ms rounding per timestamp. It preserves repeats, fermata stretching and gradual-tempo timing, including rests. The editable notation, beat units and original tempo map remain in JSON; do not use the MIDI's displayed 120 BPM as the score tempo. WAV's short articulation release and synthesizer-specific MIDI timbre need not sound identical.

Ordinary notes use a fixed 18 ms separation with a short release, rather than shortening long notes by a percentage. Slurred boundaries overlap by 15 ms; true ties have one attack. These are disclosed practice-rendering choices, not replacements for source-specific articulation.
