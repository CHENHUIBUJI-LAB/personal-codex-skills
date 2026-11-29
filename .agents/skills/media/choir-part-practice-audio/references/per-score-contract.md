# Per-score contract

Create this contract after whole-score reconnaissance and before bulk transcription. It is the score-specific agreement between the source, transcription, renderer, and delivery audit. Store it with the task outputs, not in the reusable skill.

## Required fields

Record, with page/system/measure or timestamp-like source locations where applicable:

| Area | Required content |
|---|---|
| Source hierarchy | Which symbolic source or visible edition is authoritative; how conflicts between PDF, MusicXML, MIDI, and scans will be resolved |
| Part map | Requested vocal staff identity through every layout; shared-staff voice rules; accompaniment exclusions; all branch names and unison/divisi transitions; combined or separate divisi delivery and its basis |
| Pitch map | Active clef by span, octave signs, written-versus-sounding convention, transposition, key signatures, local accidental policy, tuning, temperament, microtonal symbols |
| State ledger | Validated contiguous clef/key/meter spans, every system-start census entry, internal change points, and source evidence for each boundary |
| Rhythm map | Meter by span, pickups/incomplete bars, tuplets, grace-note convention, tremolo, free-time or proportional passages, breath/caesura policy |
| Tempo map | Printed unit and number/text, exact start and end, gradual-change shape or disclosed approximation, a-tempo targets |
| Performance order | Repeats, voltas, jumps, cuts, Segno/Coda/Fine, and the expanded performed sequence while retaining printed identifiers |
| Connection map | Tie, slur, phrase arc, glissando, lyric melisma, articulation, fermata, and other sound-connection semantics |
| Extraction calibration | Per page/system staff geometry; per font/glyph musical-anchor offsets; raster preprocessing; confidence and overlay checks |
| Renderer capability | Which contract features the chosen renderer represents exactly, approximately, or not at all; required adapters or alternate engine |
| Uncertainty register | Every consequential unresolved reading, evidence tried, and required action before delivery |

Keep this contract and the inventory as concise sections of the existing audit; do not create duplicate plan/report files. Freeze the musical interpretation before transcription. If later evidence changes it, update the existing record and regenerate every affected artifact.

Separate printed notation, handwritten annotations, user-requested cuts, and disclosed performance choices. Do not treat handwriting as authoritative automatically. If the user authorizes a first version despite ambiguous annotations, state the chosen edition/order (for example, printed score only) and proceed within that scope; unresolved pitch or rhythm still requires resolution before claiming source accuracy.

The contract's prose summary does not replace the machine-readable ledger. Store the ledger beside the outputs and copy its `state_spans` into the transcription JSON. Run `scripts/validate_score_state_ledger.py LEDGER.json --score SCORE.json` before rendering; if it fails, correct the inventory or transcription instead of bypassing the gate.

## Reusable invariants versus score-local values

Reuse these process invariants:

- survey the complete score before extracting;
- calibrate visible musical anchors instead of trusting raw glyph boxes;
- derive pitches from the active clef and score-local pitch rules;
- classify every curved connector from its visible endpoints and span;
- preserve the printed tempo unit before normalization;
- validate the final WAV independently against the visible source.

Do not reuse these values from another score:

- PDF fonts, character codes, notehead offsets, coordinate bands, staff spacing, or staff indices;
- bass clef as a certainty, or a fixed written/sounding octave convention;
- A4 = 440 Hz, twelve-tone equal temperament, or any other tuning when the score says otherwise;
- key signatures, tempo marks, measure numbers, repeat layout, or tempo-curve interpolation;
- exactly two vocal branches, fixed stem directions, or a permanent branch ordering;
- title-specific corrections or hard-coded exceptions.

When a successful score exposes a useful lesson, promote only the method that discovered and verified the answer. Leave the answer itself in that score's contract.

## Capability routing

Before rendering, compare the contract with the candidate engine:

1. Both bundled command-line entry points use one engine; read `rendering-format.md` before choosing it.
2. Use that engine only for the subset it explicitly supports; `tempo_end_bpm` is one representation, not a universal interpretation of ritardando or accelerando.
3. Use MusicXML/MuseScore or another symbolic engine for independent voices, richer ornaments, microtonality, non-linear tempo instructions, or notation-dependent playback when it is more faithful.
4. If no available engine represents a feature exactly, implement and test a score-local adapter or disclose the approximation. Never silently delete or flatten the feature.

The delivery gate remains source-to-WAV regardless of route. A better internal representation is useful, but it is not evidence that the audible result matches the score.
