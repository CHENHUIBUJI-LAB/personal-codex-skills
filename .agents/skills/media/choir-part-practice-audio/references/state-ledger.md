# Clef, key, and meter state ledger

Use this ledger for every measured score. It turns the visual system census into a checkable state machine so an opening signature cannot be applied silently to the whole piece.

## JSON shape

```json
{
  "measure_count": 79,
  "systems": [
    {
      "system": 1,
      "page": 1,
      "start_measure": 1,
      "end_measure": 6,
      "clef": "bass",
      "key_signature": ["Bb", "Eb", "Ab", "Db", "Gb"],
      "meter": "4/4",
      "evidence": "page 1 system 1 opening glyphs"
    }
  ],
  "state_spans": [
    {
      "start_measure": 1,
      "end_measure": 58,
      "clef": "bass",
      "key_signature": ["Bb", "Eb", "Ab", "Db", "Gb"],
      "meter": "4/4",
      "evidence": ["page 1 system 1 opening", "repeated at later system starts"]
    },
    {
      "start_measure": 59,
      "end_measure": 79,
      "clef": "bass",
      "key_signature": ["Bb", "Eb", "Ab"],
      "meter": "4/4",
      "evidence": ["page 8 system 1 end double bar", "page 8 system 2 opening"]
    }
  ],
  "change_points": [
    {
      "measure": 59,
      "categories": ["key_signature"],
      "evidence": "three-flat signature after m58 double bar and at m59 system opening"
    }
  ]
}
```

Use sounding accidental names in printed order, such as `Bb`, `Eb`, `F#`. Use `[]` for no sharps or flats. Describe nonstandard or microtonal signatures without forcing them into this simple list and route them to a renderer that supports them.

This base schema represents states that take effect at measure boundaries. If a clef, key, or meter change takes effect inside a measure, record its exact beat in the inventory and use a score-specific subdivision or symbolic representation; do not round it to the next measure merely to satisfy this validator.

## Required invariants

- `systems` covers every printed measure exactly once in page/system order.
- Every system entry records the visible opening state, even when unchanged.
- `state_spans` covers measure 1 through `measure_count` without a gap or overlap.
- Every span carries nonempty source evidence.
- Every changed clef, key signature, or meter has a `change_points` entry at the new span's first measure.
- The system-opening state agrees with the state span active at that system's first measure. A courtesy change printed at the previous system's end belongs to the following measure/span.
- The transcription JSON embeds the same `state_spans`; a single top-level key string is insufficient when more than one key span exists.

Validate with:

```powershell
py scripts/validate_score_state_ledger.py path\to\state-ledger.json --score path\to\transcription.json
```

Do not render after a failed validation. If a state symbol is unreadable, keep the affected span unresolved and request a better source rather than inheriting the previous state.
