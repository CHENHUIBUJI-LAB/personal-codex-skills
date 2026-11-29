# Whole-score reconnaissance

Complete this phase for every new score before transcription. Its purpose is to discover the score's own visual grammar rather than impose conventions learned from another file.

## 1. Survey every page

Render every page at readable resolution and inspect the full page before cropping individual systems. Record:

- title, edition, arrangement, language, performance notes, legends, and instrumentation;
- page count, printed measure numbers, system boundaries, staff count, brackets/braces, and omitted empty staves;
- whether pages change layout, condense voices, introduce divisi, or reorder/hide parts;
- scan rotation, distortion, clipping, faint marks, handwriting, watermarks, or font substitutions.

Do not begin coordinate extraction from page 1 and assume later pages match.

## 2. Build a score-information inventory

Use a table with at least these fields:

| Page/system/measure | Category | Printed evidence | Interpretation | Scope/end | Confidence/action |
|---|---|---|---|---|---|

Inventory all information that can affect playback:

- **Part identity:** staff labels, SATB order, brackets, lyrics alignment, shared voices, stem conventions, divisi/unison, cue notes, ossias, and accompaniment exclusion.
- **Pitch grammar:** clefs and changes, octave signs, transposition notices, key signatures and cancellations, local accidentals, tuning reference, microtonal or nonstandard accidentals.
- **Rhythm grammar:** meters and changes, pickup/incomplete bars, tuplets, beams, dots, grace-note convention, tremolo notation, multimeasure rests, cadenzas, and senza misura passages.
- **Tempo map:** every metronome mark with its exact note-value unit and number; textual marks such as rit., rall., accel., a tempo, rubato, meno mosso, più mosso, or localized equivalents; arrows, dashed extensions, and the exact measure/beat where they start and end.
- **Performance order:** repeats, voltas, D.C./D.S., Segno, Coda, Fine, jumps, cuts, and rehearsal-only alternatives.
- **Connection and expression:** ties, slurs, phrase arcs, fermatas, breath marks, articulations, dynamics, hairpins, and text instructions that affect duration, attack, or separation.

Retain the raw printed appearance in the inventory. A normalized interpretation alone can hide whether a symbol was misidentified.

### Mandatory system-state census

For every system containing the selected vocal part, record the system number, page, first and last printed measure, active clef, ordered key-signature accidentals, accidental count, meter, and visible evidence. Do this even when a system merely repeats the preceding state. Then scan inside every system at:

- double bars, final bars, repeat bars, section boundaries, and rehearsal marks;
- any cluster of accidentals before the next note;
- every printed clef or meter glyph, including courtesy marks at the preceding system's end.

Reconcile each end-of-system courtesy mark with the next system's opening signature. A mismatch is a stop condition, not permission to choose the first reading. For vector PDFs, count candidate glyphs mechanically and confirm the count and order visually; for raster sources, use zoomed crops. Local accidentals beside notes must not be mistaken for key signatures.

Convert the census into the state ledger defined in [state-ledger.md](state-ledger.md). Run its validator before bulk pitch transcription. The absence of extracted text is not evidence that the state did not change.

## 3. Choose score-specific extraction rules

After the inventory, select methods based on the source rather than a fixed template:

- **MusicXML/MuseScore:** parse semantic elements, then visually confirm layout-dependent voice assignment and navigation.
- **MIDI:** inspect tracks/channels and tempo events, but compare against the visible score when available.
- **Vector PDF:** combine full-page rendering with text, glyph, line, and path extraction. Calibrate each page/system and embedded music font independently. Character codes and bounding boxes are not semantic truth.
- **Raster PDF/image:** deskew and enhance as needed; use OCR or optical music recognition only for candidates and confirm every consequential reading visually.

Never reuse absolute x/y bands, glyph-to-symbol mappings, staff spacing, notehead offsets, or part indices from another score. Recalibrate when a page or system changes scale, layout, font, clef, or staff composition. Save all measurements and mappings in the task's per-score contract; they must not become defaults in the reusable skill.

After choosing the extraction method, complete [per-score-contract.md](per-score-contract.md). The contract must describe both the score and the chosen renderer's limits. Do not select a renderer merely because it worked for a previous score.

## 4. Discover tempo marks adaptively

A tempo mark may be a note glyph plus `= number`, words only, an abbreviation, a localized phrase, a parenthesized instruction, or a gradual line extending across measures. It may be above the top staff, above the affected vocal staff, between systems, or repeated for several parts.

For each candidate:

1. inspect the full system and neighboring systems;
2. identify the beat unit from the printed note symbol, including dots;
3. record the literal number or text;
4. determine the effective measure/beat and the end of its scope;
5. only then normalize it for rendering.

If a gradual change has no numerical endpoint, retain it as an explicitly disclosed performance approximation rather than inventing an exact value silently. Do not assume the change is linear or spans a whole measure; record the chosen curve and its evidence in the per-score contract.

## 5. Stop conditions

Do not start final transcription while any of these remain unresolved:

- the requested vocal staff or divisi branch cannot be followed across all systems;
- a clef, key, meter, tempo unit, navigation mark, or layout change has unknown scope;
- the state ledger has a gap, overlap, unsupported boundary, system mismatch, or failed validation;
- a nonstandard symbol materially affects pitch, rhythm, order, or articulation;
- the source is too unclear to distinguish consequential marks.

Resolve the item with better rendering, nearby context, symbolic data, or user clarification. Mark genuinely unreadable items explicitly rather than importing assumptions from a previous score.
