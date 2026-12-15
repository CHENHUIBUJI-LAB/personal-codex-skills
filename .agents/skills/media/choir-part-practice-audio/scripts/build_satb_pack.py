"""Build the original-tempo audio plus shared-score videos."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import render_variable_practice as engine
from parts import load_parts, practice_plan


def combined_stream(
    score: dict,
    branch_count: int | None = None,
) -> list[dict]:
    if score.get("role") == "piano":
        events = engine.merge_ties(engine.flatten(score, 0, 1))
        return [dict(e, midi=m) for e in events for m in e.get("piano_chord", [e["midi"]])]
    count = 2 if branch_count == 2 or engine.has_divisi(score) else 1
    streams = [engine.merge_ties(engine.flatten(score, branch, 1.0)) for branch in range(count)]
    return streams[0] if len(streams) == 1 else engine.combine_branches(streams)


def mixes(roles, parts, targets, ensemble):
    streams = {name: combined_stream(part) for name, part in parts.items()}
    # Only collapse shared attacks within one written part. Keep independently
    # marked parts separate even when their pitches happen to coincide.
    def shared_rhythm(event):
        return event.get("sound") in {"spoken", "shaker", "clap", "stomp"}

    rhythm = {}
    for stream in streams.values():
        for event in stream:
            if shared_rhythm(event):
                key = round(event["start"] * engine.SAMPLE_RATE), event["sound"]
                previous = rhythm.get(key)
                if previous is None or event["seconds"] > previous["seconds"]:
                    rhythm[key] = event.copy()
                if event.get("accent") or (previous and previous.get("accent")):
                    rhythm[key]["accent"] = True

    def with_rhythm(events):
        return [e for e in events if not shared_rhythm(e)] + list(rhythm.values())

    yield ensemble, with_rhythm(e for stream in streams.values() for e in stream), []
    sung = {
        (e["occurrence"])
        for name, part in parts.items()
        if roles[name] == "voice"
        for branch in range(2 if engine.has_divisi(part) else 1)
        for e in engine.flatten(part, branch, 1)
        if e["midi"] is not None or e.get("note") == "x"
    }
    interludes = [
        e
        for name in streams
        if roles[name] == "piano"
        for e in streams[name]
        if e["occurrence"] not in sung and e["midi"] is not None
    ]
    for label, (name, branch) in targets.items():
        if roles[name] == "body":
            yield label, streams[name], []
            continue
        lead = streams[name]
        guides = [
            e
            for other in streams
            if other != name and roles[other] == "voice"
            for e in streams[other]
        ]
        if branch is not None:
            lead = engine.merge_ties(engine.flatten(parts[name], branch, 1))
            shared = {(e["start"], e["midi"], e["seconds"]) for e in lead}
            guides.extend(
                e
                for e in engine.merge_ties(engine.flatten(parts[name], 1 - branch, 1))
                if (e["start"], e["midi"], e["seconds"]) not in shared
            )
        yield label, with_rhythm(lead + interludes), guides


def convert_mp3(source: Path, destination: Path, ffmpeg: Path) -> None:
    subprocess.run(
        [
            str(ffmpeg),
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(source),
            "-c:a",
            "libmp3lame",
            "-b:a",
            "160k",
            "-map_metadata",
            "-1",
            str(destination),
        ],
        check=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build score-selected original-tempo tracks and 1080p videos."
    )
    parser.add_argument("project", type=Path)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--ffmpeg")
    args = parser.parse_args()

    project = args.project.resolve()
    out_dir = args.out_dir.resolve()
    if not project.is_dir():
        raise FileNotFoundError(project)
    roles, parts = load_parts(project)
    targets, ensemble = practice_plan(roles, parts)
    existing = [
        out_dir / f"{name}.{kind}"
        for name in (*targets, ensemble)
        for kind in ("mp3", "mp4")
        if (out_dir / f"{name}.{kind}").exists()
    ]
    if existing:
        raise FileExistsError(
            "Refusing to overwrite deliveries: " + ", ".join(path.name for path in existing)
        )

    ffmpeg = Path(
        args.ffmpeg
        or shutil.which("ffmpeg")
        or "E:/codex/codingstudy/tmp/choir-audio-tools/python/"
        "imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v9.0.2.exe"
    )
    if not ffmpeg.is_file():
        raise FileNotFoundError(ffmpeg)
    out_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix=".rendering-", dir=out_dir) as temp:
        work = Path(temp)
        audio_dir = work / "audio"
        audio_dir.mkdir()
        for label, events, guides in mixes(roles, parts, targets, ensemble):
            source = work / f"{label}.wav"
            engine.render_wav(events, source, practice=label != ensemble, guides=guides)
            convert_mp3(source, audio_dir / f"{label}.mp3", ffmpeg)

        video_dir = work / "video"
        subprocess.run(
            [
                sys.executable,
                str(Path(__file__).with_name("render_dynamic_score.py")),
                str(project),
                "--audio-dir",
                str(audio_dir),
                "--out-dir",
                str(video_dir),
                "--ffmpeg",
                str(ffmpeg),
            ],
            check=True,
        )
        expected_videos = {f"{voice}.mp4" for voice in (*targets, ensemble)}
        missing = sorted(name for name in expected_videos if not (video_dir / name).is_file())
        if missing:
            raise RuntimeError("Dynamic-score renderer omitted: " + ", ".join(missing))

        for path in sorted(audio_dir.glob("*.mp3")):
            shutil.move(str(path), out_dir / path.name)
        for path in sorted(video_dir.glob("*.mp4")):
            shutil.move(str(path), out_dir / path.name)

    print(out_dir)


if __name__ == "__main__":
    main()
