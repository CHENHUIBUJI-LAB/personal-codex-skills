# Pitch and curved-line validation

## Calibrate the active pitch system before reading pitches

For a standard five-line staff in a vector PDF, obtain the y positions of all five horizontal staff lines in the selected vocal staff. For scans, measure them from a deskewed high-resolution crop. Let one staff position (line to adjacent space) equal half the distance between adjacent staff lines. If the source uses another staff system, derive its positions from its printed convention instead of forcing a five-line mapping.

First identify the active clef, octave signs, transposition notice, and written-versus-sounding convention for that span. As one common example, in ordinary concert-pitch bass clef the lines from bottom to top are G2, B2, D3, F3, A3 and the spaces are A2, C3, E3, G3. Baritone clef, treble-8, octave signs, clef changes, and transposing editions require different mappings. Ledger positions continue from the active mapping. Map each notehead's musical anchor to the nearest valid position.

PDF character boxes often include stems, blank descent space, or font-specific padding. `char.top`, `char.bottom`, and the geometric box center may all differ from the notehead anchor. For each embedded music font and notehead glyph family:

1. choose at least two noteheads visibly centered on known staff lines;
2. measure the offset from the extracted coordinate to the visible musical anchor;
3. apply that calibrated offset to the remaining noteheads;
4. render zoomed overlays for low, middle, and high notes and require the anchors to land on the expected line/space grid.

Do not accept a calibration merely because synthesized frequencies match the transcription: the audio and transcription can share the same systematic error.

Check three anchors distributed across the used range and across every materially different clef or layout. If any anchor differs, fix the geometry or pitch-system interpretation rather than applying a blanket transposition. Accidentals change pitch but not staff position and normally expire at the barline. Respect printed or requested tuning and temperament; only when both are absent may synthesis fall back, with disclosure, to A4 = 440 Hz in twelve-tone equal temperament.

## Numbered scores and ambiguous scan marks

Record the printed `1=<pitch>`, the chosen sounding octave of an undotted `1`, and the evidence for that octave separately. Do not carry F3, E-flat3, or a male-octave convention from a previous score. Compare low, middle and high anchors in the selected part; if the edition leaves the register implicit, disclose the register interpretation rather than calling it an explicit printed marking.

Distinguish octave dots above/below digits, rhythmic dots beside digits, duration underlines, and barlines. A higher stacked digit at a divisi is not sufficient evidence of an octave: inspect its actual octave dot. When marks touch a digit or phrase arc, inspect the native scan pixels or a clearer source rather than enlarging a low-resolution preview repeatedly.

## Classify arcs by endpoints and scope

Match each arc endpoint to its notehead, including arcs that cross a barline or span several notes.

- An explicit tie joins consecutive equal sounding pitches: sum durations and synthesize one attack.
- A multi-note slur or phrase arc preserves every note, including repeated pitches or equal first/last pitches. Mark its internal transitions as slurred.
- A separate inner tie can coexist with the phrase arc. Classify the two curves independently; never infer a tie solely because adjacent notes under a phrase arc have the same pitch.

A tie continuation with a different selected pitch is a validation failure. Reinspect the notehead, accidental, divisi branch, and arc endpoints. Do not repair it by transposing or by deleting a note.

When extracting vector curves, inspect Bezier control points in the PDF path. Bounding boxes derived only from path endpoints may report zero height for a real curved tie or slur. For ambiguous two-note same-pitch curves, inspect placement, separate inner ties, voice assignment and the edition's convention; retain uncertainty if those do not establish the curve's role.

## Key signature, tonality, and tuning

Keep these separate:

- Clef maps staff positions to note names.
- Key signature supplies default sharps or flats and may suggest, but does not alone prove, the tonal center.
- Tuning and temperament fix absolute frequencies and interval sizes. Under the fallback A4 = 440 Hz in twelve-tone equal temperament, C4 is about 261.63 Hz regardless of key signature; another tuning or temperament changes that result.

Record a passage with no sharps/flats as `no sharps or flats` unless tonal analysis is actually required; do not automatically label it C major. Record the printed tempo note value as well as its number, because dotted-quarter = 72 and quarter = 72 are different playback speeds.

## Audio check

At each true tie, inspect the waveform or event list for a single onset. At each slurred transition, ensure the preceding note reaches the transition and the next note has a softened attack. Non-slurred syllabic notes may retain a short articulation gap.

For the delivery sample, do not inspect renderer event lists or transcription JSON. First derive an expected note/timing list from the visible score alone and freeze that record. Then derive an observed note/timing list from the final WAV alone using listening, pitch detection, onset/envelope inspection, or a combination. Compare the two records. Treat an audio-vs-JSON match only as an internal diagnostic, never as proof that the delivered audio matches the score.
