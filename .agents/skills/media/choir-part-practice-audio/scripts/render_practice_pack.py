from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def renderer_path() -> Path:
    renderer = Path(__file__).resolve().with_name("render_variable_practice.py")
    if not renderer.is_file():
        raise FileNotFoundError(
            "The bundled renderer is not installed at " + str(renderer)
        )
    return renderer


def find_renderer_python(explicit: str | None = None) -> str:
    candidates: list[str] = []
    if explicit:
        candidates.append(explicit)
    candidates.append(sys.executable)
    configured = os.environ.get("CODEX_WORKSPACE_PYTHON")
    if configured:
        candidates.append(configured)
    candidates.append(
        str(
            Path.home()
            / ".cache"
            / "codex-runtimes"
            / "codex-primary-runtime"
            / "dependencies"
            / "python"
            / "python.exe"
        )
    )
    for command in ("python3", "python"):
        located = shutil.which(command)
        if located:
            candidates.append(located)

    checked: set[str] = set()
    for candidate in candidates:
        if not candidate or candidate in checked:
            continue
        checked.add(candidate)
        try:
            result = subprocess.run(
                [candidate, "-c", "import numpy"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=15,
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        if result.returncode == 0:
            return candidate
    raise RuntimeError(
        "No Python interpreter with a working numpy installation was found. "
        "Pass --python PATH or load the Codex workspace dependencies."
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Render exact-tempo and slowed piano practice audio for any choir part."
    )
    parser.add_argument("json_path", type=Path)
    parser.add_argument("--out-dir", type=Path, default=None)
    parser.add_argument("--slow-ratio", type=float)
    parser.add_argument("--no-slow", action="store_true")
    parser.add_argument("--stem", help="Output basename (default: input filename)")
    parser.add_argument("--part", help="Selected vocal-part label (default: JSON part, or 'part')")
    parser.add_argument("--divisi-mode", choices=("auto", "combined", "separate"),
                        help="Combine or separate divisi (default: JSON value, or auto)")
    parser.add_argument(
        "--python", help="Python interpreter used for the numpy-based audio renderer"
    )
    args = parser.parse_args()

    source = args.json_path.resolve()
    if not source.is_file():
        raise FileNotFoundError(source)
    score = json.loads(source.read_text(encoding="utf-8-sig"))
    tempo = float(score.get("tempo_bpm", 72))
    if tempo <= 0:
        raise ValueError("tempo_bpm must be positive")
    if args.slow_ratio is not None and not args.no_slow and not 0.25 <= args.slow_ratio < 1.0:
        raise ValueError("--slow-ratio must be at least 0.25 and less than 1.0")

    out_dir = (args.out_dir or source.parent).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    renderer = renderer_path()
    renderer_python = find_renderer_python(args.python)
    command = [renderer_python, str(renderer), str(source), "--out-dir", str(out_dir)]
    if args.slow_ratio is not None:
        command.extend(["--slow-ratio", str(args.slow_ratio)])
    if args.no_slow:
        command.append("--no-slow")
    if args.stem:
        command.extend(["--stem", args.stem])
    if args.part is not None:
        command.extend(["--part", args.part])
    if args.divisi_mode is not None:
        command.extend(["--divisi-mode", args.divisi_mode])
    subprocess.run(command, check=True)


if __name__ == "__main__":
    main()
