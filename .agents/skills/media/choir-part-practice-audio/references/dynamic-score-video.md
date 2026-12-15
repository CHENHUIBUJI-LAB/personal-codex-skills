# Choir Dynamic Score Video

Use this workflow when the user wants a moving score alongside choir practice audio. The shared visual shows the reviewed staff list. Each audio part receives its own video with the same picture and that part's audio.

## Inputs and dependencies

- Use a validated `ledger.json` and an ordered `tracks.json`, for example `{"D":"voice","S":"voice","A":"voice","P":"body","R":"piano","L":"piano"}`. Include only actual staves. Each key identifies a same-named JSON file. Use unique IDs starting with a Latin letter, followed by letters, digits, underscores or hyphens. Ledger clefs follow this order. Write full rests on inactive staves. For legacy projects without an inventory, conventional S/A/T/B and R/L files are recognized and vocals are displayed.
- Voice lines receive practice tracks. Include shared body gestures and spoken cues in every mix. Set `practice_track: true` on a body part only for a requested separate track. The ensemble (`SATB` for standard order or `ALL`) includes all staves. The pack follows `divisi_mode` and `branch_names`. Use separate staff files for independent rhythms. Piano `notes` can contain full simultaneous chords. Split partial ties or independent piano layers before rendering.
- All part files must use the same performance order. Each performed measure must have an event on every staff so the engraved systems share one clock.
- Python packages: `verovio`, `resvg-py`, `Pillow`, and NumPy.
- FFmpeg with `libx264`, AAC, and `libmp3lame` support.
- The bundled Salamander piano bank and room impulse, as required by the existing audio renderer.

The source PDF is still authoritative for score reading. Verovio does not recognize a scan. The adapter engraves a score only after the transcription and state ledger are validated.

The video adapter reads these notation-only event fields without changing rendered playback:

- `written_beats` is the engraved duration when it differs from the playback event duration.
- `printed_grace: true` engraves the event as an unaccented grace note.
- `lyric` places one syllable beneath that note. A dash places a lyric continuation hyphen instead.

The optional `upper_mordent` field names the sounding upper neighbour, e.g. `G3` over `F3`. It adds a printed ornament and plays main–upper–main within the original time.

Keep these fields separate from playback fields so the audio renderer cannot silently invent a different timing.

## Visual contract

Only five header fields are allowed, also in custom renderers. Use the first staff’s `title` and `author` (fallback `composer`), the silent metronome including current measure and meter, current/total pages and the selected part. Use concise source credits. Omit unavailable metadata. Keep instructions and explanatory captions off the frame, including at entries and meter changes. Preserve the source notation and lyrics.

- 1440 × 1080 pixels (4:3), 30 frames per second.
- Three systems per page. Check lyrics and staff clearance on the densest system.
- The top line shows printed measure, meter and silent beats. The active downbeat is orange with a dark rim, other active beats blue. Derive `clock` from `flatten` before merging ties. Keep walking through silence. Compound 6/8, 9/8 and 12/8 group by threes. Override with measure `beat_groups` in denominator units, e.g. `[2,3]` in 5/8. Use `pickup_offset` in quarters for missing leading time in an incomplete bar.
- For local tempo changes, supply measure `clock_points` such as `[[0,0],[2,2],[4,4.5]]` in quarter offsets and elapsed seconds from that bar start. Include every event edge, pulse, wedge endpoint and hold boundary in a nonlinear passage. Linear interpolation between points replaces the bar tempo and includes any fermata. Copy the same map to all parts and check against the source clock. Never estimate time from the spacing of noteheads.
- A small blue vertical cursor runs beneath the active system. Its horizontal position follows each measure's printed span and elapsed audio time. Monotone cubic interpolation smooths the path through changing measure widths, so uneven engraving cannot turn into visible cursor stutter.
- Page changes are hard cuts at the first performed event of the next page.
- Use the same master with a persistent Chinese voice label and abbreviation above the score. Check the label and the mix together.

`video-timeline.json` retains page, row, horizontal position, and performance time for each cursor anchor. Page images and encoded intermediates are temporary.

## Commands

Build the selected original-tempo MP3 files and videos from a project:

```powershell
python scripts/build_satb_pack.py path\to\project --out-dir path\to\output
```

Render or rerender videos from existing MP3 files:

```powershell
python scripts/render_dynamic_score.py path\to\project `
  --audio-dir path\to\mp3-files --out-dir path\to\output
```

`--voices S,A,T,B,SATB` selects outputs. The default includes the complete plan.

## Default media delivery

- One 160 kbps MP3 per mix. Standard SATB example: `S.mp3`, `A.mp3`, `T.mp3`, `B.mp3`, `SATB.mp3`.
- Matching H.264/AAC MP4 files with the same names.
- Original tempo only unless the user asks for a slowed version.
- Video CRF 21 with a 1600 kbps cap. Mostly white score pages encode well below that cap.

The part MP3s include continuous low-level flute accompaniment from the other vocal parts. `SATB.mp3` has no cue layer. The videos use the matching part or ensemble audio and the common score clock.

## Failure checks

Stop before moving final files when:

- any staff clocks disagree;
- Verovio cannot represent a key or clef;
- a written duration has no exact notation mapping;
- a tie endpoint is missing or joins a different pitch;
- a selected audio file is missing;
- FFmpeg fails while encoding or muxing.

Keep the structured score and timeline as engineering files. Remove encoded masters, page images, WAV, MIDI, and temporary render directories after successful delivery unless the user asks to retain them.
