---
name: staff-to-audio
description: Convert staff notation or numbered notation from images, PDFs, MusicXML, MIDI, or text into verified pure audio and MIDI. Use when Codex needs to transcribe a score by measure, preserve rests, ties, slurs, fermatas, grace notes or uncertain readings, validate meter, and render WAV/MIDI output without using lyrics as the source of rhythm or pitch.
---

# Staff to Audio

## Non-negotiable rule

Transcribe the notation first. Lyrics may help visually locate a phrase, but must never determine pitch count, rhythm, ties, or phrase grouping.

## Workflow

1. Capture the best source.
   - Use the highest-resolution uploaded image/PDF available. If needed, recover the original attachment from local session artifacts.
   - For images, crop each system and create zoomed or annotated staff-line views before finalizing uncertain notes.
   - Prefer MusicXML or MIDI when available; use images only when no symbolic file is provided.

2. Read global score facts.
   - Record clef, key signature, time signature, tempo, pickup bars, repeats, volta endings, and final barlines.
   - Treat all event durations as quarter-note beats unless the user asks for another unit.
   - Apply key signature and accidentals correctly; accidentals last through the measure and reset at the next barline.

3. Transcribe by measure, not by lyric.
   - Identify barlines before assigning rhythm.
   - Map staff positions to note names using the clef and key signature.
   - Derive durations from notehead type, stems, flags, beams, dots, rests, tuplets, and ties.
   - Preserve rests explicitly.
   - Mark uncertain notes with `"uncertain": "reason"` instead of silently guessing.

4. Handle curved lines correctly.
   - Tie: same pitch joined by a tie. Sustain/merge the tied durations; do not reattack the second note. In JSON, use one combined event or mark `"tie_to_next": true` / `"tie_from_prev": true`.
   - Slur: different notes under a phrase arc. Keep every note; mark `"slur": "start"`, `"continue"`, or `"stop"` and render legato. Do not collapse a slur into one note.
   - Melisma: one lyric syllable over several notes. Ignore the lyric; keep all notes from the staff.

5. Validate before rendering.
   - Every complete measure must equal the time signature. Mark pickup/incomplete bars with `"allow_incomplete": true`.
   - Check tied notes have the same pitch.
   - Recheck beamed groups, dotted notes, tuplets, rests, and all notes near ledger lines.
   - Keep an audit list of uncertain measures and revisit them with zoomed crops.

6. Render and deliver.
   - Store the final transcription JSON next to the audio output.
   - Run `scripts/render_score_audio.py` to generate WAV, MIDI, a readable Markdown table, and normalized event JSON.
   - Deliver the WAV/MIDI paths plus the measure table. Mention any remaining uncertain measures.

## JSON format

Use this shape for the renderer:

```json
{
  "title": "example-score",
  "tempo_bpm": 56,
  "time_signature": "4/4",
  "key_signature": "one sharp",
  "fermata_factor": 1.55,
  "measures": [
    [
      { "note": "D5", "duration": "eighth" },
      { "note": "B4", "duration": "eighth" },
      { "note": "D5", "beats": 1.0, "slur": "start" },
      { "note": "E5", "beats": 1.0, "slur": "stop" }
    ],
    {
      "allow_incomplete": true,
      "events": [
        { "note": "rest", "beats": 1.0 },
        { "note": "F#4", "beats": 3.0, "fermata": true }
      ]
    }
  ]
}
```

Supported `duration` values: `whole`, `half`, `quarter`, `eighth`, `sixteenth`, `thirty-second`, with optional `dotted-` or `double-dotted-` prefix, for example `dotted-quarter`.

For numbered notation, first convert scale degrees to note names using `1=<key>`, octave dots, accidentals, and rhythmic marks, then use the same JSON format.

## Renderer

Run:

```bash
python scripts/render_score_audio.py path/to/transcription.json --out-dir path/to/output
```

If plain `python` is unavailable, use the bundled workspace Python discovered via `load_workspace_dependencies`. The renderer needs `numpy`.

The script validates meter, merges same-pitch ties, preserves slurred notes as separate events, applies fermata playback stretching, and writes:

- `<title>.wav`
- `<title>.mid`
- `<title>_transcription.md`
- `<title>_events.json`

If validation fails, fix the transcription instead of forcing output.
