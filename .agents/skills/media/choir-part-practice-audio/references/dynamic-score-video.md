# SATB Dynamic Score Video

Use this workflow when the user wants a moving score alongside choir practice audio. The shared visual shows a newly engraved four-staff SATB score. Each audio part receives its own video with the same picture and that part's audio.

## Inputs and dependencies

- A project directory containing `S.json`, `A.json`, `T.json`, `B.json`, `R.json`, `L.json`, and a validated `ledger.json`.
- The four vocal JSON files must use the same performance order. Each performed measure must have an event on every staff so the engraved systems share one clock.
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

- 1440 × 1080 pixels (4:3), 30 frames per second.
- Three systems per page, four vocal staves per system.
- Staff order is S, A, T, B.
- A small blue vertical cursor runs beneath the active system. Its horizontal position follows each measure's printed span and elapsed audio time. Monotone cubic interpolation smooths the path through changing measure widths, so uneven engraving cannot turn into visible cursor stutter.
- Page changes are hard cuts at the first performed event of the next page.
- Use the same master with a persistent Chinese voice label and abbreviation above the score. Check the label and the mix together.

`video-timeline.json` retains page, row, horizontal position, and performance time for each cursor anchor. Page images and encoded intermediates are temporary.

## Commands

Build five original-tempo MP3 files and five videos from a project:

```powershell
python scripts/build_satb_pack.py path\to\project --out-dir path\to\output
```

Render or rerender videos from existing MP3 files:

```powershell
python scripts/render_dynamic_score.py path\to\project `
  --audio-dir path\to\mp3-files --out-dir path\to\output
```

`--voices S,A,T,B,SATB` selects outputs. The default includes all five.

## Default media delivery

- Five 160 kbps MP3 files: `S.mp3`, `A.mp3`, `T.mp3`, `B.mp3`, `SATB.mp3`.
- Five H.264/AAC MP4 files with the same names.
- Original tempo only unless the user asks for a slowed version.
- Video CRF 21 with a 1600 kbps cap. Mostly white score pages encode well below that cap.

The part MP3s include continuous low-level flute accompaniment from the other vocal parts. `SATB.mp3` has no cue layer. The videos use the matching part or ensemble audio and the common score clock.

## Failure checks

Stop before moving final files when:

- the four vocal performance clocks disagree;
- Verovio cannot represent a key or clef;
- a written duration has no exact notation mapping;
- a tie endpoint is missing or joins a different pitch;
- a selected audio file is missing;
- FFmpeg fails while encoding or muxing.

Keep the structured score and timeline as engineering files. Remove encoded masters, page images, WAV, MIDI, and temporary render directories after successful delivery unless the user asks to retain them.
