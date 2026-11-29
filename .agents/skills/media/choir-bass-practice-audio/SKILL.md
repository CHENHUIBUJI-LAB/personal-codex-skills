---
name: choir-bass-practice-audio
description: Extract BASS/B1 or another explicitly requested choir part from PDF, scanned or numbered scores, images, MusicXML, MXL, MuseScore, MIDI, or notation text, and create source-checked practice WAV and MIDI. Use for learning a choir part, not separating voices from a recording.
---

# Choir Bass Practice Audio

Turn the user's score into a trustworthy BASS practice pack. Accuracy is more important than pretending that optical recognition is certain.

BASS is the default, not a forced choice. Follow an explicitly requested part or branch (B1, B2, tenor, alto, soprano), trace that identity through crossings and divisi, and label the outputs accordingly. This skill is self-contained: Python 3.10+ and NumPy run its audio tools; a separate `staff-to-audio` installation is not required.

## Default deliverables

Unless the user asks otherwise, produce:

- bass-only WAV at the score's marked tempo;
- a 75% tempo WAV for practice;
- MIDI;
- the source transcription JSON and a measure-by-measure Markdown table;
- a short audit stating the selected staff/voice, performance order, and any unresolved readings.

Use a clear piano-like tone. Preserve rests, ties, articulation-relevant note separation, fermatas, pickups, tuplets, tempo changes, meter changes, key changes, repeats, voltas, D.C./D.S., Segno, Coda, and Fine when they affect playback. If the score has no tempo marking, use quarter note = 72 only as a disclosed practice default.

## Route by source format

1. Prefer symbolic notation when available: MusicXML/MXL, MuseScore, then MIDI. Do not optical-transcribe a PDF if the same upload includes symbolic notation.
2. For MuseScore files, use an installed MuseScore CLI to export MusicXML when available. For MIDI, inspect track/channel names and compare the notes to the visible score when one is supplied.
3. For PDF, use an available PDF skill or renderer such as PyMuPDF, pypdfium2, or Poppler to inspect every relevant page at high resolution. For raster PDFs, recover an embedded source image when it preserves more detail than a page preview. For images, inspect the original resolution. Make zoomed crops of each vocal system and ambiguous measure.
4. If a scan is skewed, faint, or clipped, improve the view before transcribing. Never infer missing pitches or rhythm from lyrics.

## Reconnoiter the whole score first

Before selecting coordinates, transcribing notes, or choosing a renderer, read [references/score-reconnaissance.md](references/score-reconnaissance.md) and complete a score-specific inventory across every page. Do not reuse a previous score's staff order, font metrics, coordinate bands, symbol glyphs, tempo-marker position, or notation conventions.

The inventory must locate and record, with page/system/measure evidence:

- vocal staff identities and every layout, clef, divisi, unison, cue, or condensation change;
- all key signatures, cancellations, local accidentals, meters, pickups, incomplete bars, and bar-number conventions;
- all absolute and relative tempo information, including the printed note-value unit, number, text, dashed extent, arrows, and where each mark becomes effective;
- repeats, voltas, D.C./D.S., Segno, Coda, Fine, cuts, and the resulting performed order;
- ties, slurs, fermatas, tuplets, grace notes, articulations, dynamics, and other marks that change timing or sound;
- per-page/system staff geometry, embedded music fonts or raster quality, and any ambiguous or nonstandard symbols.

Only after this inventory is complete may the workflow choose extraction rules for that score. Turn the inventory into the per-score contract described in [references/per-score-contract.md](references/per-score-contract.md), and freeze that contract before bulk transcription. Treat extracted text, character codes, and coordinates as clues rather than universal semantics; confirm them against the rendered page. Put the inventory, contract, and unresolved items in the audit.

For any measured score, also read [references/state-ledger.md](references/state-ledger.md), build a machine-readable clef/key/meter state ledger, and run `scripts/validate_score_state_ledger.py` before bulk pitch transcription. The ledger must census every system start and every internal double bar, repeat barline, explicit clef, key signature/cancellation, and meter mark. It must cover every printed measure exactly once with contiguous state spans. A global key-signature constant is forbidden unless the validated ledger proves that the key never changes. Embed the validated `state_spans` in the transcription JSON even if the renderer consumes already-resolved pitches.

Generalize the process, not the constants. Lessons established by a successful score—whole-score reconnaissance, independent glyph-anchor calibration, explicit curve classification, and source-to-WAV delivery checks—are reusable invariants. Its fonts, offsets, staff indices, clefs, tunings, tempo values, measure numbers, number of bass branches, and interpolation choices are not. Keep score-specific adapters and measurements with that task's outputs; never write them back into this reusable skill as title-specific exceptions.

## Select the actual BASS line

Read [references/bass-identification.md](references/bass-identification.md) whenever the source is a full score, the voice label is missing, or voices share a staff.

Record the evidence used to select the part. Verify the selection again after every page turn or system-layout change. Do not confuse the lowest staff on the page with BASS: a piano reduction, organ part, continuo, or orchestral bass may sit below the choir.

If multiple bass branches are distinct, generate separate labeled outputs unless the user names one. Support any number of branches and changes between unison and divisi over time; do not assume that every score has exactly Bass 1 and Bass 2. If they are momentarily divisi on one staff, preserve branch identity and generate separate practice tracks where possible; do not turn them into an unexplained chord. If Tenor and Bass share a staff, follow voice assignment and stem direction rather than simply choosing the lowest printed note.

## Transcribe and verify

Use [references/rendering-format.md](references/rendering-format.md) for the bundled renderer's exact input format, supported features, and limits. In particular:

- establish clef, key, meter, tempo, pickup, barlines, and navigation before entering notes;
- resolve each note against the state span active at that printed measure; never let the first system's clef, key, or meter silently become a whole-score default;
- transcribe by measure from noteheads, stems, beams, dots, rests, tuplets, accidentals, ties, and slurs;
- apply accidentals only through the current measure unless the notation explicitly carries them;
- expand the performed order for repeats and navigation marks in the audio, while retaining printed measure identifiers in the audit;
- mark a doubtful event with `uncertain` and revisit it using another crop or adjacent musical context;
- validate every complete measure against its active meter and ensure tie continuations use the same pitch;
- do a second visual pass that ignores the first transcription and checks staff position, octave, duration, and rests.

For PDF or image transcription, calibrate pitch from the actual staff geometry before reading any note. Read [references/pitch-and-curves-validation.md](references/pitch-and-curves-validation.md). Never convert a notehead's raw page coordinate with a guessed pixel or point interval. For a standard five-line staff, derive the line names from the active clef, octave signs, transposition, and any clef changes; bass clef is only one common case. Confirm at least one low, middle, and high anchor note. Respect any printed or user-specified tuning and temperament. Use A4 = 440 Hz in twelve-tone equal temperament only as a disclosed fallback when neither is specified.

At every state-span boundary, independently verify at least one note affected by the change. For a key change, choose a pitch whose accidental differs between the old and new signatures when the passage contains one. This check must use the visible score and the active signature, not a pitch already resolved by the transcription code.

For vector PDFs, do not assume a character bounding-box edge is the notehead position. Determine the musical anchor separately for each embedded music font/glyph family by matching visible noteheads to known staff lines, record the measured offset, and verify it on zoomed overlays. A frequency check against audio generated from the same transcription is circular and cannot validate the transcription's pitch.

Record every tempo mark as `(printed note value, printed number or text, effective measure/beat, scope/end)`. Convert to quarter-note BPM only for a renderer that requires it. For example, dotted-quarter = 72 becomes quarter = 108, whereas quarter = 72 remains quarter = 72. Recheck textual changes such as `rit.`, `molto rit.`, `a tempo`, and speed-up instructions at their exact printed positions. Do not assume a gradual change is linear: infer its intended shape from the notation and musical context, use a symbolic renderer when it preserves the instruction better, or disclose the chosen approximation.

Do not search for tempo marks at a fixed coordinate or require one engraving style. They may appear above any staff or system, use a music glyph plus text, words only, abbreviations, localized language, arrows, dashed continuation lines, or gradual-change wedges. First discover the mark visually in the full-page reconnaissance, then interpret its scope from placement and notation context.

Audit every curved connector separately:

- first identify the arc's own endpoints and span; equal pitches elsewhere beneath a long phrase arc do not by themselves establish a tie;
- an explicit tie joining consecutive equal sounding pitches becomes one sustained event with no second attack;
- a slur or phrase arc retains every note, including repeated pitches, with legato transitions and no artificial silent gap;
- reject any `tie_to_next` whose following pitch differs, and inspect the source again rather than silently merging it;
- distinguish a separate inner tie from the enclosing phrase arc; when two-note same-pitch engraving is genuinely ambiguous, record and resolve that reading.

In vector PDFs, inspect Bezier path commands and their control points. Some PDF extractors report only curve endpoints in `top`/`bottom`, which can make a visibly curved tie appear to have zero height and be missed.

The score can contain meter, key, tempo, branch, tuning, or notation changes that exceed the base renderer's event model. Split such passages into validated sections, adapt the event data and renderer, or use a symbolic notation engine; never flatten a change silently. Treat swing, free time, feathered beams, nested tuplets, tremolo, ornaments, glissandi, microtones, breath/caesura timing, spoken or unpitched material, and proportional notation as routing decisions rather than forcing them into ordinary fixed-pitch note events.

## Render

Choose the renderer only after freezing the per-score contract. The included JSON renderers are fallbacks for notation they can represent faithfully, not a required route for every score.

Save the verified JSON beside the intended outputs and run:

```powershell
py scripts/render_practice_pack.py path\to\bass.json --out-dir path\to\output
```

This wrapper and `render_variable_practice.py` use the same bundled engine. Use `--slow-ratio 0.6` through `0.9` for a requested practice speed, `--no-slow` for original speed only, and `--stem` for the output basename. The engine validates measure totals, resolves either endpoint of an explicit tie/slur, rejects dangling or unequal-pitch ties, expands `performance_order`, and keeps long-note releases short and fixed. It supports up to two branches aligned on a shared event grid. The JSON keeps the notation and tempo map; the MIDI is a **performance MIDI**, with timing baked into a fixed-120-BPM clock to match WAV timing. Do not describe that MIDI as an editable reproduction of the engraved meter/tempo map.

For more branches, non-440 tuning, microtonality, beat-local/non-linear tempo curves, free time, or unsupported ornaments, use a deliberate adapter or symbolic engine. Document the approximation instead of storing an unsupported instruction in a field the renderer cannot play. Renaming or annotating a JSON file must not change its musical meaning.

## Delivery gate

Do not present files until a five-measure delivery sample passes. After rendering, select the sample with `scripts/select_delivery_check_measures.py`; do not hand-pick easy measures. When the transcription contains validated `state_spans`, the selector automatically reserves a slot for a clef/key/meter change. Use the inventory to ensure the sample also covers other consequential change points or difficult notation; if it still misses the most consequential event, replace its complexity slot deterministically and record the rule. For scores with fewer than five measures, inspect every measure. For genuinely unmeasured music, inspect five clearly bounded, reproducible passages and document their source locations instead.

The selector reports each selection's reason. Use `--replace-complexity MEASURE` for a source-identified mandatory substitution and `--output PATH` to freeze the result, or copy the complete selection into the existing audit. The seed excludes titles, file paths and prose annotations. Select after musical data are finalized; retain the same sample while correcting metadata. On a musical correction after a failed gate, advance `--round`. Inspect other consequential state changes as targeted additions when five measures cannot cover them.

For each selected measure, perform the final gate using only the source score and the delivered audio. The transcription JSON, MIDI events, renderer input, and earlier audit are not admissible evidence for passing this gate. Check:

- the correct BASS staff and, where applicable, the correct Bass 1 or Bass 2 branch;
- clef, key signature, local accidentals, pitch, and octave;
- meter, onset order, note/rest values, dots, tuplets, and total measure duration;
- ties, slurs, articulations, fermatas, and whether the WAV attacks or connects them correctly;
- tempo at that location and the performed order created by repeats or navigation marks.

Use this independent order:

1. Before opening the transcription or event data, read each sampled measure directly from a rendered source crop and write a separate expected-performance record: pitches, octave, onset order, durations, rests, ties/slurs, tempo unit, tempo number, and branch. For clef, key, and meter, trace backward in the source to the most recent explicit state mark and cite its page/system/measure evidence; a sampled crop that omits the active signature is not self-sufficient.
2. Inspect or measure only the final WAV for that measure: detected frequencies, onset times, sounding durations, silence, reattacks, and continuous boundaries.
3. Compare the score-derived record with the WAV-derived record. A measure passes only when they agree.

Check actual note endings, rest intervals, and attacks, not only a frequency window near each note's middle. Continuous energy at a join does not prove that a tie has no reattack; inspect the onset/envelope as well. A very small frequency error demonstrates synthesis tuning, not confidence in the score reading. These checks must remain independent of renderer events even when a reusable measurement script is used.

Automated checks that confirm the WAV matches the JSON, or that reuse pitches/timings imported from the transcription, do not satisfy this gate. JSON/MIDI structural invariants may be checked earlier as diagnostics, but they cannot contribute to the final five-measure pass decision. Record both independent records and their comparison in the audit.

Record the five printed measure identifiers and a pass/fail result for every item in the Markdown audit. A sample passes only when all five measures pass every applicable item. If any sampled measure fails:

1. stop delivery;
2. inspect every measure of the selected BASS part against the source, not only similar passages;
3. correct the transcription or renderer and regenerate all affected WAV, MIDI, JSON, and audit files;
4. rerun automated invariants such as measure totals and same-pitch ties;
5. select a new five-measure sample using the next `--round` value and repeat the gate.

If the new sample still fails, repeat the full-score correction cycle. Do not deliver until the sample passes, unless the source itself is unreadable; in that case, state the exact unresolved measures and ask for a clearer source instead of claiming completion.

After the five-measure gate passes, also:

- confirm the audio begins with the correct first performed bass event, including a pickup or initial rest;
- check the number of performed measures after repeat expansion;
- listen to or programmatically inspect a short excerpt for octave and timing errors;
- validate that every tie joins identical selected pitches and that every printed slur has no inserted silent gap in the WAV;
- list every remaining uncertain measure plainly.

Embed the WAV in the response with an absolute local path so it is playable in the app. Link the MIDI, JSON, and Markdown audit with absolute paths. Never describe the result as fully verified if any event remains uncertain.
