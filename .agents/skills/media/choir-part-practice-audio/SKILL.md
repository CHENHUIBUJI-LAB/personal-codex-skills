---
name: choir-part-practice-audio
description: Extract requested choir parts from PDF, scanned or numbered scores, images, MusicXML, MXL, MuseScore, MIDI, or notation text, and create source-checked piano practice audio plus 1080p beat-synchronized dynamic-score videos. Choose combined harmony or separate divisi versions; research a reference tempo when no numerical tempo is printed. Use for learning from a score, not separating voices from a recording.
metadata:
  version: "2.3.0"
---

# Choir Part Practice Audio

Turn the user's score into a trustworthy piano practice pack for the requested vocal part. Accuracy is more important than pretending that optical recognition is certain.

Honor explicit part requests. Otherwise, without asking, deliver all written vocal parts separately plus a full ensemble at the score's original tempo (SATB: S, A, T, B and SATB). For a single part deliver it once. Trace each identity through crossings and divisi. Mix aligned clean piano tracks before flute cues, include shared introductions only once, check synchronization and peak headroom, and verify the ensemble against the score. This skill is self-contained: Python 3.10+ and NumPy run its audio tools; a separate `staff-to-audio` installation is not required.

## Default deliverables

Unless the user asks otherwise, produce:

- one original-tempo 160 kbps MP3 per selected part plus the ensemble;
- a matching 1080p MP4 per mix with a shared score, silent visual beats and track label;
- the structured per-staff event data and a measure-by-measure Markdown table;
- a short audit stating the selected staff/voice, performance order, and any unresolved readings.

Use WAV, MIDI and page images as temporary quality-control artifacts and remove them after delivery unless the user asks to keep them. A slowdown is opt-in. When requested, render the extra MP3s at the chosen ratio and either reuse the shared score picture for differently timed videos or deliver audio only.

For two subparts, follow an explicit user choice of combined harmony or separate versions. Otherwise judge the whole requested part: a few short, mostly shared-rhythm splits in an otherwise unison line may share one file with both pitches sounding at the split; sustained separate melodies, repeated independent rhythms or substantial divergence need separate versions. State the decision and its musical basis briefly. Keep S/A/T/B as separate main-part files when those are requested; combining divisi does not mean mixing different main parts. Preserve common unisons and branch-specific rests. A specifically requested subpart may be rendered alone. More than two subparts need a suitable adapter or engine.

## Piano voice profile

Use the bundled, user-approved piano voice as the default for practice audio:

- Salamander Grand Piano V3 v8, 48 kHz stereo 16-bit PCM, with 30 recorded root keys from A0 through C8 and nearest-key repitching.
- A 1 ms attack guard; no artificial slow attack. A normal note holds its notated duration, then receives an approximately 48 ms damping tail. Slurred boundaries overlap by 35 ms and use about 36 ms damping; staccato uses a 55% gate and about 40 ms damping.
- No mechanical key-release samples. They sounded conspicuous and unrealistic in user testing.
- Narrow the naturally wide AB stereo image to width 0.55.
- Convolve a restrained real recording-suite impulse at a wet level of about −25.5 dB. Remove the impulse's direct component, band-limit the wet path to 90–10,000 Hz, and keep the result within the original duration.
- Equalize comparison candidates by overall RMS rather than peak level. Final practice WAVs target approximately 0.148 RMS and must remain below 0.95 peak.

These parameters are the selected default, not an invitation to add extra reverb, EQ, compression or release effects silently. If a score or user asks for a different acoustic treatment, make the change explicitly and rerender.

Use sampled acoustic piano for every selected part. The bundled WAV engine plays 48 kHz stereo Salamander Grand Piano recordings (Yamaha C5), keeps a focused near-field image, and adds a restrained real-room early ambience; MIDI explicitly selects General MIDI Acoustic Grand Piano. The renderer requires `assets/salamander-piano-v8-stereo.npz` and `assets/steinman-recording-suite-ir.wav`. The Git repository intentionally does not track these two files. On a new machine, use the user's existing authorized copies (often in the prior installed skill's `assets/`), place them beside `assets/LICENSE.txt`, and verify they load before promising WAVs. A missing asset must fail explicitly; do not substitute oscillator synthesis. Do not add artificial key-release samples, replace natural piano decay with an organ-like sustained tone, or re-strike tied notes to keep them loud. Preserve rests, ties, articulation-relevant note separation, fermatas, pickups, tuplets, tempo changes, meter changes, key changes, repeats, voltas, D.C./D.S., Segno, Coda, and Fine when they affect playback. For missing numerical tempo, use the reference-performance workflow below before choosing a practice default.

## Resolve missing numerical tempo

First inspect the entire score for numerical and textual tempo information. A term such as `Tempo di marcia` is tempo guidance even without a BPM number. Preserve it when researching a numerical practice speed.

1. Search online using the exact title, composer and, when known, arranger or edition; prefer the same arrangement and an identifiable performer or publisher. Confirm the melody or an identifiable passage, since a title alone can name a different song. If only another arrangement is found, use it for tempo reference and keep the user's score authoritative for notes and performance order.
2. Open the actual source page and access/listen to playable audio or video. A search snippet, advertised duration or inaccessible player is insufficient evidence of measured tempo. Reuse available media tools for local analysis; do not upload the user's score to an external service merely to estimate speed.
3. Measure beat spacing in stable, score-aligned passages, and compare more than one passage when the performance varies. Resolve half/double-tempo ambiguity using the score's beat unit and known phrase rhythm. Exclude introductions, applause and prolonged fermatas from a steady-tempo estimate; never divide whole video duration by printed measures.
4. Record the source title/URL, performer, measured passage timestamps, estimated BPM/range and the chosen practice BPM in the existing audit and JSON `tempo_provenance`. Label a reference-derived or rounded practice tempo as an interpretation, not a mark printed by the composer. Retain score-marked tempo changes separately.
5. If no usable matching media can be accessed or the beat remains ambiguous, say so and choose a disclosed practice tempo consistent with available textual guidance, or ask when the choice materially affects the task. With no other evidence, quarter note = 72 remains an explicitly disclosed fallback, not a measured result.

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

Generalize the process, not the constants. Lessons established by a successful score—whole-score reconnaissance, independent glyph-anchor calibration, explicit curve classification, and source-to-WAV delivery checks—are reusable invariants. Its fonts, offsets, staff indices, clefs, tunings, tempo values, measure numbers, number of vocal branches, and interpolation choices are not. Keep score-specific adapters and measurements with that task's outputs; never write them back into this reusable skill as title-specific exceptions.

## Plan tracks from the source

Before rendering, map every written staff, including late entries, additional singing lines, each piano hand and any independent body rhythm, to `tracks.json` in score order. Reconcile the staff census against both the ensemble mix and the solo list. Give sustained independent lines their own practice track. Use shared unisons and the divisi decision below for brief parallel splits. Include all written accompaniment exactly once in the ensemble, including fully instrumental measures. Preserve true ensemble rests.

Read [references/dynamic-score-video.md](references/dynamic-score-video.md) for the track and clock contract and [references/rendering-format.md](references/rendering-format.md) for dynamics and sound events. Record source staff, printed endpoints, repeated occurrences and sound legends before encoding dynamics or effects. Verify the first attack after silence, each meter change, one marked and one adjacent unmarked line, and every effect type against decoded audio. Check for a single attack through sustained hairpins. Keep arrangement-specific mappings and text in the project.

## Select the requested vocal part

Read [references/part-identification.md](references/part-identification.md) whenever the source is a full score, the voice label is missing, or voices share a staff.

Record the evidence used to select the part. Verify the selection again after every page turn or system-layout change. Identify the choir group before selecting its vocal staff: a piano reduction, organ part, continuo, or orchestral staff is not the requested voice merely because of its position or register.

Identify both branches before deciding their delivery mode. Support changes between unison and divisi over time; do not assume a permanent split or a particular register. Preserve their source-defined identities, including voice crossings, even when delivering combined harmony. If two vocal parts share a staff, follow labels, voice assignment and verified stem conventions rather than sorting notes by height.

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

### Rechecking a scan and revising an existing transcription

1. Treat OMR differences, other model outputs, and rehearsal feedback as candidates. Read the original independently before choosing either version. Locate the printed measure from a numbered system and count barlines. Keep the staff label, clef, signature, adjacent bars, lyrics and both ends of any cross-system curve available alongside the detail crop. Check that the crop belongs to the intended staff.
2. For every proposed change, record the original page/system, part, measure, beat, old and proposed reading, and decisive visible evidence in the existing audit. Count line/space steps from the local five lines at the notehead's x position. Check ledger lines and clef octave. Convert relative singing numbers only after establishing the tonic and register. Inspect the entire measure for the actual accidental and its scope. Watermark strokes alone cannot establish a natural. Read a grace head and its accidental separately from its host.
3. Count noteheads and attacks before balancing durations. Require a visible rest glyph to replace a note with a rest. Inspect hollow heads on lines, stems, ties and adjacent bars when OMR drops a sustained note. Count augmentation dots and all partial beams or flags independently. Compare onset offsets as well as totals: a dotted eighth plus sixteenth and a double-dotted eighth plus thirty-second both fill one quarter. Distinguish written values from grace playback time. If only meter supports a missing dot, label the reading inferred. Preserve the last supported reading and flag uncertainty when the scan cannot settle a disagreement.
4. After insertions, deletions or regrouping, re-anchor lyrics by syllable and source onset across the phrase. Check melismas, repeated syllables, grace notes and tied continuations for shifted, lost or duplicated text. Compare the full changed measure and its neighbors with the prior version. Check UTF-8 titles and lyrics in the saved files. Reconcile the audit and score table with the actual final changes.
5. In addition to the delivery sample, check each edited passage against its independent source reading in the affected output. Inspect decoded attacks, pitch and silence plus a frame from each affected score page. Verify written staff position against sounding pitch for octave clefs, especially tenor: test a known anchor through the actual engraving engine to catch double transposition. Check visible beam groups against the source, since grouping by identical onset can leave sequential notes unjoined. Verify each video carries the corresponding audio. Report which checks ran and which readings remain inferred. File counts, matching encodes and assertions against edited JSON establish packaging or implementation consistency only.

## Render

Choose the renderer only after freezing the per-score contract. The included JSON renderers are fallbacks for notation they can represent faithfully, not a required route for every score.

Save the verified JSON beside the intended outputs and run:

```powershell
python scripts/render_practice_pack.py path\to\part.json --part soprano --divisi-mode auto --out-dir path\to\output
```

This wrapper and `render_variable_practice.py` use the same bundled engine. Use `--slow-ratio 0.6` through `0.9` for a requested practice speed, `--no-slow` for original speed only, and `--stem` for the output basename. The engine validates measure totals, resolves either endpoint of an explicit tie/slur, rejects dangling or unequal-pitch ties, expands `performance_order`, and uses a short natural damping tail after the notated duration. It supports up to two branches aligned on a shared event grid. The JSON keeps the notation and tempo map; the MIDI is a **performance MIDI**, with timing baked into a fixed-120-BPM clock to match WAV timing. Do not describe that MIDI as an editable reproduction of the engraved meter/tempo map.

Set JSON `part` to the selected vocal part and, for two subparts, set `branch_names` to their actual labels, such as `["S1", "S2"]`. `--part` overrides the overall part label. JSON `divisi_mode` or `--divisi-mode` accepts `auto` (default), `combined` or `separate`. Auto makes a disclosed sparse-divisi decision described in `rendering-format.md`; review its suitability against the musical inventory and override it for a clear user choice or score-specific musical reason. Combined mode retains both pitches at splits and sounds shared unison strikes once. Separate mode writes both labeled sets, appending `1` and `2` when names are absent. These labels describe the already-selected transcription; the renderer does not extract a voice from a full-score JSON. Reuse an available Python 3.10+ interpreter with NumPy; on Windows, verify it works rather than assuming the `python` command is installed instead of a Store alias. The wrapper also searches the Codex runtime interpreter when available.

For more branches, non-440 tuning, microtonality, beat-local/non-linear tempo curves, free time, or unsupported ornaments, use a deliberate adapter or symbolic engine. Document the approximation instead of storing an unsupported instruction in a field the renderer cannot play. Renaming or annotating a JSON file must not change its musical meaning.

## Dynamic-score video

For a request that includes moving score video, read [references/dynamic-score-video.md](references/dynamic-score-video.md). Engrave the reviewed staff inventory from the validated event data with Verovio. Do not place the cursor on a scan when the user asks for a uniform redrawn score.

The standard page contains three systems in source staff order at 1440 × 1080 (4:3) and 30 FPS. Put one blue cursor beneath the active system. Derive its position from the measure's printed span and elapsed performance time, then use monotone cubic interpolation within each system so uneven note spacing does not become cursor-speed stutter. Always show the printed measure and silent accent-aware beat dots at the top, including through rests, intros and interludes. Use `scripts/build_satb_pack.py` for the reviewed original-tempo mixes and videos, or `scripts/render_dynamic_score.py` when the audio already exists.

Limit the header in every renderer, including custom adapters, to the title, author credits, silent metronome (current measure, meter and beat dots), page number and current part. Omit missing credits. Keep rehearsal instructions, entrance prompts, meter-change announcements, edition notes and mix descriptions out of the video. Preserve original musical directions on the staff. Inspect a meter change and a rest for stray captions.

Use one shared score master and overlay the part name in the top margin of each video. Mux each part and the ensemble with its matching audio. Preserve `video-timeline.json` and the structured score. Remove the silent video master, page images, WAV, MIDI and temporary render directory after successful packaging.

## Dynamics by voice

Keep each staff and divisi branch on its own performed timeline. Apply its own envelope to the lead piano and to each quiet flute guide before mixing. Retain 90% of the written dB contrast in individual practice mixes and full contrast in the ensemble. Custom adapters must pass the originating event to `add_note` and use `piano_gain` on merged piano notes. Deduplicate unisons only when their envelopes agree. Use one gain calibration for the guide mix across the piece.

Preserve `fp` as one attack with a rapid drop to piano. In `f < fp < fff`, build to the attack, drop, then grow from piano. Use explicit destinations first. For open wedges, scale the change by written duration and carry the reached level forward as described in [rendering-format.md](references/rendering-format.md). Support sustained piano crescendos with the bundled decay compensation. Preserve the natural release and avoid a second attack on ties.

Check early and late RMS windows within a sustained note as well as the change between notes. Compare marked and adjacent unmarked stems at fixed gain, including a flute guide in a practice mix. Verify the decoded output separately. Report measured changes separately from programmed gain.

## Full practice pack mix

Use piano for the target and continuous quiet flute guides for the other singing lines (peak cap 5040/32768). Preserve written piano interludes. Mix all marked spoken rhythms (short cabasa), claps, stomps and shakers into every part and the ensemble. Deduplicate simultaneous identical gestures across voices. Export a separate rhythm track only on request. Keep the ensemble free of flute guides. Use one audio mix per MP3 and its video. Retain original speed by default. Add no audible beat track.

## Long-rest ensemble cues

For individual rendering outside the SATB pack, including a single requested voice in a full score, check for consecutive written rests totaling at least four quarter units in performed order. When present, transcribe and verify the other vocal staves for cues, including notes sustained into the gaps. Honor requests for pure solo. Keep the pure piano WAV through delivery checking. Deliver the cued audio as the main listening version when cues exist. For a part-only source or missing reliable supporting material, disclose the limitation and use solo.

Run `python scripts/rest_cues.py target.json solo.wav guided.wav other1.json other2.json ...` using the corresponding solo WAV from this render. Supply all other vocal parts once, excluding instruments and the target. Use `--ratio .75` for 75% playback, `--tone strings` for synthesized bowed strings instead of the default synthesized flute, and `--min-beats 4` to adjust the threshold. For separate divisi pass `--branch 1` or `--branch 2` with its own solo WAV. Combined divisi requires both branches resting. Use the same score clock, including shared fermatas and cuts, throughout. If no guide sounds, package the solo once. Convert the selected WAV to MP3 after checking.

Apply the five-measure gate below to the solo and check the same passages in the final guided WAV against the score. Additionally inspect the longest filled gap, its re-entry and any distinct tempo/navigation boundaries. Verify other parts' pitches, rhythm and sustained notes, collective silence, and the absence of cue spill into target notes. Record cue coverage and tone. Include the guided audio in the correction cycle.

## Delivery gate

Do not present files until a five-measure delivery sample passes. After rendering, select the sample with `scripts/select_delivery_check_measures.py`; do not hand-pick easy measures. When the transcription contains validated `state_spans`, the selector automatically reserves a slot for a clef/key/meter change. Use the inventory to ensure the sample also covers other consequential change points or difficult notation; if it still misses the most consequential event, replace its complexity slot deterministically and record the rule. For scores with fewer than five measures, inspect every measure. For genuinely unmeasured music, inspect five clearly bounded, reproducible passages and document their source locations instead.

The selector reports each selection's reason. Use `--replace-complexity MEASURE` for a source-identified mandatory substitution and `--output PATH` to freeze the result, or copy the complete selection into the existing audit. The seed excludes titles, file paths and prose annotations. Select after musical data are finalized; retain the same sample while correcting metadata. On a musical correction after a failed gate, advance `--round`. Inspect other consequential state changes as targeted additions when five measures cannot cover them.

For each selected measure, perform the final gate using only the source score and the delivered audio. The transcription JSON, MIDI events, renderer input, and earlier audit are not admissible evidence for passing this gate. Check:

- the requested vocal staff and correct subpart in each separate version, or both pitches and their rhythms in combined divisi;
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
2. inspect every measure of the selected vocal part against the source, not only similar passages;
3. correct the transcription or renderer and regenerate all affected WAV, MIDI, JSON, and audit files;
4. rerun automated invariants such as measure totals and same-pitch ties;
5. select a new five-measure sample using the next `--round` value and repeat the gate.

If the new sample still fails, repeat the full-score correction cycle. Do not deliver until the sample passes, unless the source itself is unreadable; in that case, state the exact unresolved measures and ask for a clearer source instead of claiming completion.

After the five-measure gate passes, also:

- confirm each version begins with its correct first performed event, including a pickup or initial rest;
- check the number of performed measures after repeat expansion;
- listen to or programmatically inspect a short excerpt for octave and timing errors;
- validate that every tie joins identical selected pitches and that every printed slur has no inserted silent gap in the WAV;
- list every remaining uncertain measure plainly.

Embed the delivered MP3 or MP4 with an absolute local path so it is playable in the app. Link the structured score and Markdown audit with absolute paths. Never describe the result as fully verified if any event remains uncertain. Retain WAV and MIDI only when requested; otherwise remove them after the final media has been checked.
