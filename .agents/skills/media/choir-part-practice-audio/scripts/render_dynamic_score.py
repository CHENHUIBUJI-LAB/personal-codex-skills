"""Render one shared 4:3 SATB score video to each requested practice track."""

from __future__ import annotations

import argparse
import bisect
import json
import math
import shutil
import subprocess
import tempfile
from pathlib import Path

from choir_score import (
    SCORE_HEIGHT,
    SCORE_WIDTH,
    SYSTEM_HEIGHT,
    SYSTEM_SPACING,
    SYSTEM_TOP,
    VOICES,
    build_pages,
    font_path,
)
from PIL import Image, ImageDraw, ImageFont

FPS = 30
CURSOR_COLOR = (24, 112, 220)


def find_ffmpeg(explicit: str | None = None) -> Path:
    candidates = [
        Path(explicit) if explicit else None,
        Path(
            "E:/codex/codingstudy/tmp/choir-audio-tools/python/"
            "imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v9.0.2.exe"
        ),
        Path(shutil.which("ffmpeg") or ""),
    ]
    for candidate in candidates:
        if candidate and candidate.is_file():
            return candidate
    raise FileNotFoundError("ffmpeg was not found; pass --ffmpeg")


def cursor_center(keyframe: dict) -> tuple[int, int]:
    x = max(12, min(SCORE_WIDTH - 12, int(keyframe["x"])))
    y = SYSTEM_TOP + int(keyframe["row"]) * SYSTEM_SPACING + SYSTEM_HEIGHT + 30
    return x, y


def pchip_slopes(times: list[float], values: list[float]) -> list[float]:
    count = len(times)
    if count < 2:
        return [0.0] * count
    gaps = [times[index + 1] - times[index] for index in range(count - 1)]
    deltas = [
        (values[index + 1] - values[index]) / gaps[index]
        for index in range(count - 1)
    ]
    slopes = [0.0] * count
    slopes[0] = deltas[0]
    slopes[-1] = deltas[-1]
    for index in range(1, count - 1):
        before, after = deltas[index - 1], deltas[index]
        if before == 0 or after == 0 or before * after < 0:
            slopes[index] = 0
        else:
            weight1 = 2 * gaps[index] + gaps[index - 1]
            weight2 = gaps[index] + 2 * gaps[index - 1]
            slopes[index] = (weight1 + weight2) / (
                weight1 / before + weight2 / after
            )
    return slopes


def prepare_paths(keyframes: list[dict]) -> list[dict]:
    grouped: dict[tuple[int, int], list[dict]] = {}
    for keyframe in keyframes:
        key = int(keyframe["page"]), int(keyframe["row"])
        grouped.setdefault(key, []).append(keyframe)
    paths = []
    for (page, row), points in grouped.items():
        points.sort(key=lambda item: item["time"])
        unique = []
        for point in points:
            if unique and abs(point["time"] - unique[-1]["time"]) < 1e-6:
                unique[-1] = point
            else:
                unique.append(point)
        times = [float(point["time"]) for point in unique]
        values = [float(point["x"]) for point in unique]
        paths.append(
            {
                "page": page,
                "row": row,
                "points": unique,
                "times": times,
                "values": values,
                "slopes": pchip_slopes(times, values),
                "start": times[0],
                "end": times[-1],
            }
        )
    paths.sort(key=lambda item: (item["start"], item["page"], item["row"]))
    return paths


def path_x(path: dict, time: float) -> float:
    times = path["times"]
    values = path["values"]
    slopes = path["slopes"]
    if len(times) == 1 or time <= times[0]:
        return values[0]
    if time >= times[-1]:
        return values[-1]
    index = bisect.bisect_right(times, time) - 1
    gap = times[index + 1] - times[index]
    fraction = (time - times[index]) / gap
    fraction2 = fraction * fraction
    fraction3 = fraction2 * fraction
    return (
        (2 * fraction3 - 3 * fraction2 + 1) * values[index]
        + (fraction3 - 2 * fraction2 + fraction) * gap * slopes[index]
        + (-2 * fraction3 + 3 * fraction2) * values[index + 1]
        + (fraction3 - fraction2) * gap * slopes[index + 1]
    )


def frame_at(
    time: float,
    images: list[Image.Image],
    paths: list[dict],
    pointer: int,
) -> tuple[Image.Image, int]:
    while (
        pointer + 1 < len(paths)
        and paths[pointer + 1]["start"] <= time
    ):
        pointer += 1
    current = paths[pointer]
    position = {**current["points"][-1], "x": path_x(current, time)}
    frame = images[int(position["page"])].convert("RGB")
    x, y = cursor_center(position)
    draw = ImageDraw.Draw(frame)
    draw.polygon(
        [(x, y + 3), (x - 7, y - 6), (x + 7, y - 6)],
        fill=CURSOR_COLOR,
    )
    draw.rectangle((x - 2, y + 3, x + 2, y + 16), fill=CURSOR_COLOR)
    return frame, pointer


def encode_master(
    images: list[Image.Image],
    paths: list[dict],
    output: Path,
    ffmpeg: Path,
) -> None:
    duration = float(paths[-1]["end"])
    frame_count = math.ceil(duration * FPS)
    command = [
        str(ffmpeg),
        "-y",
        "-loglevel",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{SCORE_WIDTH}x{SCORE_HEIGHT}",
        "-r",
        str(FPS),
        "-i",
        "pipe:0",
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "15",
        "-maxrate",
        "1600k",
        "-bufsize",
        "3200k",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(output),
    ]
    process = subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    pointer = 0
    assert process.stdin is not None
    for frame_index in range(frame_count):
        time = frame_index / FPS
        frame, pointer = frame_at(time, images, paths, pointer)
        process.stdin.write(frame.tobytes())
    process.stdin.close()
    error = process.stderr.read().decode("utf-8", "replace")
    if process.wait():
        raise RuntimeError(f"ffmpeg master video failed: {error}")


def mux_audio(master: Path, audio: Path, output: Path, ffmpeg: Path) -> None:
    labels = {"S": "女高 S", "A": "女低 A", "T": "男高 T", "B": "男低 B", "SATB": "合唱 SATB"}
    label = labels[audio.stem]
    badge = Image.new("RGB", (204, 48), "white")
    draw = ImageDraw.Draw(badge)
    draw.rounded_rectangle((2, 2, 201, 46), radius=10, fill=(24, 79, 137))
    draw.text((102, 23), label, font=ImageFont.truetype(font_path(), 33), anchor="mm", fill="white")
    badge_path = master.with_suffix(".png")
    badge.save(badge_path)
    command = [
        str(ffmpeg),
        "-y",
        "-loglevel",
        "error",
        "-i",
        str(master),
        "-i",
        str(audio),
        "-i", str(badge_path),
        "-filter_complex", "[0:v][2:v]overlay=main_w-overlay_w-20:4[v]",
        "-map", "[v]",
        "-map",
        "1:a:0",
        "-c:v",
        "libx264", "-preset", "veryfast", "-crf", "21",
        "-maxrate", "1600k", "-bufsize", "3200k", "-pix_fmt", "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-shortest",
        "-movflags",
        "+faststart",
        str(output),
    ]
    subprocess.run(command, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Render one shared SATB dynamic score to five audio tracks."
    )
    parser.add_argument("project", type=Path)
    parser.add_argument("--audio-dir", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--ffmpeg")
    parser.add_argument("--voices", default="S,A,T,B,SATB")
    args = parser.parse_args()

    project = args.project.resolve()
    audio_dir = args.audio_dir.resolve()
    out_dir = args.out_dir.resolve()
    voices = [
        voice.strip().upper()
        for voice in args.voices.split(",")
        if voice.strip()
    ]
    allowed = {*VOICES, "SATB"}
    if not voices or set(voices) - allowed:
        raise ValueError("--voices may contain S, A, T, B and SATB")
    outputs = []
    for voice in voices:
        audio = audio_dir / f"{voice}.mp3"
        if not audio.is_file():
            raise FileNotFoundError(audio)
        outputs.append((voice, audio, out_dir / f"{voice}.mp4"))

    images, keyframes = build_pages(project)
    if not keyframes or keyframes[-1]["time"] <= 0:
        raise ValueError("The score produced no positive video duration")
    paths = prepare_paths(keyframes)
    out_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg = find_ffmpeg(args.ffmpeg)

    with tempfile.TemporaryDirectory(prefix=".score-video-", dir=out_dir) as temp:
        master = Path(temp) / "master.mp4"
        encode_master(images, paths, master, ffmpeg)
        timeline_path = project / "video-timeline.json"
        prior_videos = []
        if timeline_path.is_file():
            prior = json.loads(timeline_path.read_text(encoding="utf-8"))
            if (
                prior.get("width") == SCORE_WIDTH
                and prior.get("height") == SCORE_HEIGHT
                and prior.get("fps") == FPS
            ):
                prior_videos = prior.get("videos", [])
        generated_videos = [output.name for _, _, output in outputs]
        manifest = {
            "width": SCORE_WIDTH,
            "height": SCORE_HEIGHT,
            "fps": FPS,
            "duration_seconds": paths[-1]["end"],
            "pages": len(images),
            "systems_per_page": 3,
            "keyframes": keyframes,
            "videos": sorted(set(prior_videos) | set(generated_videos)),
        }
        timeline_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        for _, audio, output in outputs:
            mux_audio(master, audio, output, ffmpeg)
            print(output)


if __name__ == "__main__":
    main()
