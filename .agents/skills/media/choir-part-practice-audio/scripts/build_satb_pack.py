"""Build the original-tempo SATB audio plus five shared-score videos."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import render_variable_practice as engine

VOICES = "SATB"


def combined_stream(
    score: dict,
    branch_count: int | None = None,
) -> list[dict]:
    count = 2 if branch_count == 2 or engine.has_divisi(score) else 1
    streams = [
        engine.merge_ties(engine.flatten(score, branch, 1.0))
        for branch in range(count)
    ]
    return streams[0] if len(streams) == 1 else engine.combine_branches(streams)


def audio_events(project: Path) -> tuple[dict[str, list[dict]], list[dict]]:
    parts = {
        voice: json.loads(
            (project / f"{voice}.json").read_text(encoding="utf-8-sig")
        )
        for voice in VOICES
    }
    piano = [
        json.loads((project / f"{name}.json").read_text(encoding="utf-8-sig"))
        for name in ("R", "L")
    ]
    voices = {
        voice: combined_stream(parts[voice])
        for voice in VOICES
    }
    piano_stream = engine.combine_branches(
        [combined_stream(part) for part in piano]
    )
    ensemble = engine.combine_branches(
        [*voices.values(), piano_stream]
    )
    # Share instrumental-only measures, keeping the vocal lines distinct.
    # A measure occupied by a tie continuation is still sung after the
    # playback engine merges its attack into the preceding measure.
    sung = {
        measure["number"]
        for part in parts.values()
        for measure in part["measures"]
        if any(event.get("note") != "rest" for event in measure["events"])
    }
    interludes = [e for e in piano_stream if e["measure"] not in sung and e["midi"] is not None]
    for voice in voices:
        voices[voice] = engine.combine_branches([voices[voice], interludes])
    return voices, ensemble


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
        description="Build five original-tempo MP3 tracks and five 1080p videos."
    )
    parser.add_argument("project", type=Path)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--ffmpeg")
    args = parser.parse_args()

    project = args.project.resolve()
    out_dir = args.out_dir.resolve()
    if not project.is_dir():
        raise FileNotFoundError(project)
    existing = [
        out_dir / f"{name}.{kind}"
        for name in (*VOICES, "SATB")
        for kind in ("mp3", "mp4")
        if (out_dir / f"{name}.{kind}").exists()
    ]
    if existing:
        raise FileExistsError(
            "Refusing to overwrite deliveries: "
            + ", ".join(path.name for path in existing)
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

    voices, ensemble = audio_events(project)
    with tempfile.TemporaryDirectory(prefix=".rendering-", dir=out_dir) as temp:
        work = Path(temp)
        audio_dir = work / "audio"
        audio_dir.mkdir()
        rendered = []
        for voice, events in voices.items():
            solo = work / f"{voice}-solo.wav"
            guided = work / f"{voice}-guided.wav"
            engine.render_wav(events, solo)
            others = [
                project / f"{other}.json"
                for other in VOICES
                if other != voice
            ]
            command = [
                sys.executable,
                str(Path(__file__).with_name("rest_cues.py")),
                str(project / f"{voice}.json"),
                str(solo),
                str(guided),
                *(str(path) for path in others),
                "--continuous",
            ]
            subprocess.run(command, check=True)
            source = guided if guided.exists() else solo
            convert_mp3(source, audio_dir / f"{voice}.mp3", ffmpeg)
            rendered.append(f"{voice}.mp3")

        ensemble_wav = work / "SATB.wav"
        engine.render_wav(ensemble, ensemble_wav)
        convert_mp3(ensemble_wav, audio_dir / "SATB.mp3", ffmpeg)
        rendered.append("SATB.mp3")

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
        expected_videos = {
            f"{voice}.mp4"
            for voice in (*VOICES, "SATB")
        }
        missing = sorted(
            name
            for name in expected_videos
            if not (video_dir / name).is_file()
        )
        if missing:
            raise RuntimeError(
                "Dynamic-score renderer omitted: " + ", ".join(missing)
            )

        for path in sorted(audio_dir.glob("*.mp3")):
            shutil.move(str(path), out_dir / path.name)
        for path in sorted(video_dir.glob("*.mp4")):
            shutil.move(str(path), out_dir / path.name)

    print(out_dir)


if __name__ == "__main__":
    main()
