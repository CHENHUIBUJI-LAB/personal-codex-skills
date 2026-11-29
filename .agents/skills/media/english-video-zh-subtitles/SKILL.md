---
name: english-video-zh-subtitles
description: Transcribe English speech in a user-provided video, translate it into context-aware Chinese subtitles, and burn timed subtitles into a new video. Use for English-to-Chinese video subtitling where the finished video must show the captions directly.
---

# English video to burned-in Chinese subtitles

Use the user's source video as the authority. Follow the current task's input and output locations and requested formats. If locations are not specified, use the media project's input and output folders; do not use the skill repository for media. Preserve the source file.

## Workflow

1. Inspect the source with available media tools: duration, audio and video streams, frame rate, dimensions, existing captions, and usable Chinese fonts. Check that transcription and video encoding tools actually work before promising a finished file.
2. Transcribe **the entire English speech first**, with timestamps and speaker changes where useful. Review unclear passages against the audio; mark uncertainty rather than guessing. Use relevant scene details only when they can be verified from the video.
3. Read the full transcript and consider scene, speaker intent, recurring terms, jokes, and register before drafting Chinese. Translate for natural meaning across the whole video, then divide the translation into timed cues. Preserve important wording, tone, profanity, and adult dialogue when applicable; do not euphemize or embellish by default. Follow applicable content rules.
4. Align each Chinese cue to the relevant speech. Split at natural pauses and sense boundaries, keep line lengths readable, and avoid overlapping cues or timing drift. When translation takes a different number of words, prioritize synchronization and reading time over one-to-one sentence matching.
5. Save a UTF-8 timed subtitle file (prefer `.srt`) and burn those captions into a new video with a legible Chinese font, outline or shadow, and safe margins. Keep the source aspect ratio and audio. Use a distinct output filename; do not overwrite the original or unrelated files.
6. Verify the rendered file opens, contains audio, has the expected duration, and shows correctly encoded Chinese captions at representative points near the start, middle, and end. Spot-check difficult or context-dependent lines. Report any remaining transcription uncertainty or tool limitation plainly.

If a proposed service would upload private source media outside the user's workspace, explain that transfer and obtain authorization before using it. Prefer local processing when feasible.
