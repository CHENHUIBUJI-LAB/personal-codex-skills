#!/usr/bin/env python3
"""Create and read Codex handoff bundles in a OneDrive-synced workspace."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import platform
import re
import shutil
import sys
from pathlib import Path


EXCLUDE_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    "node_modules",
    ".next",
    ".nuxt",
    "dist",
    "build",
    ".cache",
}

EXCLUDE_FILES = {
    ".env",
    ".env.local",
    ".env.production",
    "id_rsa",
    "id_ed25519",
}


def eprint(message: str) -> None:
    print(message, file=sys.stderr)


def sanitize_slug(text: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", text.strip().lower())
    slug = re.sub(r"-+", "-", slug).strip("-._")
    return slug[:60] or "handoff"


def default_roots() -> list[Path]:
    roots: list[Path] = []
    explicit = os.environ.get("CODEX_ONEDRIVE_SYNC_ROOT")
    if explicit:
        roots.append(Path(explicit))
    for name in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        value = os.environ.get(name)
        if value:
            roots.append(Path(value) / "codex-sync")
    roots.extend(
        [
            Path(r"D:\onedrive_chenhui\OneDrive\codex-sync"),
            Path(r"D:\onedrive_chenhui\codex-sync"),
            Path.home() / "OneDrive" / "codex-sync",
        ]
    )

    unique: list[Path] = []
    seen: set[str] = set()
    for root in roots:
        key = str(root).lower()
        if key not in seen:
            unique.append(root)
            seen.add(key)
    return unique


def resolve_root(root_arg: str | None = None, create: bool = False) -> Path:
    if root_arg:
        root = Path(root_arg).expanduser()
    else:
        existing = [root for root in default_roots() if root.exists()]
        root = existing[0] if existing else default_roots()[0]

    root = root.resolve()
    if create:
        for subdir in ("handoffs", "inbox", "archive"):
            (root / subdir).mkdir(parents=True, exist_ok=True)
    return root


def read_summary(args: argparse.Namespace) -> str:
    if args.summary_file:
        return Path(args.summary_file).read_text(encoding="utf-8")
    if args.summary:
        return args.summary
    return (
        "## Goal\n\n"
        "- TODO: State the user's goal.\n\n"
        "## Current Status\n\n"
        "- TODO: State what has been done and what remains.\n\n"
        "## Important Context\n\n"
        "- TODO: Add relevant files, decisions, commands, and test results.\n\n"
        "## Resume Prompt\n\n"
        "Continue from this handoff. Read this bundle, inspect any included files, "
        "then proceed with the user's latest goal.\n"
    )


def safe_relative_path(path: Path, base: Path) -> Path:
    try:
        return path.resolve().relative_to(base.resolve())
    except ValueError:
        digest = hashlib.sha1(str(path.resolve()).encode("utf-8")).hexdigest()[:10]
        name = sanitize_slug(str(path.drive).replace(":", "") + "-" + "-".join(path.parts[-4:]))
        return Path("_external") / f"{digest}-{name}"


def should_skip(path: Path) -> bool:
    if path.name in EXCLUDE_FILES:
        return True
    if path.name.lower().endswith((".pem", ".key", ".pfx", ".p12")):
        return True
    return False


def copy_file(src: Path, dst: Path, max_bytes: int) -> dict[str, object]:
    stat = src.stat()
    if stat.st_size > max_bytes:
        return {
            "source": str(src),
            "copied": False,
            "reason": f"larger than max file size ({max_bytes} bytes)",
            "size": stat.st_size,
        }
    if should_skip(src):
        return {"source": str(src), "copied": False, "reason": "sensitive filename"}
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return {
        "source": str(src),
        "bundle_path": str(dst),
        "copied": True,
        "size": stat.st_size,
        "sha256": hashlib.sha256(dst.read_bytes()).hexdigest(),
    }


def copy_include(src: Path, base: Path, files_root: Path, max_bytes: int) -> list[dict[str, object]]:
    src = src.expanduser().resolve()
    records: list[dict[str, object]] = []
    if not src.exists():
        return [{"source": str(src), "copied": False, "reason": "not found"}]

    if src.is_file():
        rel = safe_relative_path(src, base)
        records.append(copy_file(src, files_root / rel, max_bytes))
        return records

    if src.is_dir():
        for current, dirs, files in os.walk(src):
            current_path = Path(current)
            dirs[:] = [name for name in dirs if name not in EXCLUDE_DIRS]
            for filename in files:
                child = current_path / filename
                if should_skip(child):
                    records.append({"source": str(child), "copied": False, "reason": "sensitive filename"})
                    continue
                rel = safe_relative_path(child, base)
                records.append(copy_file(child, files_root / rel, max_bytes))
        return records

    return [{"source": str(src), "copied": False, "reason": "unsupported path type"}]


def write_handoff_md(
    path: Path,
    title: str,
    summary: str,
    manifest: dict[str, object],
    file_records: list[dict[str, object]],
) -> None:
    copied = [record for record in file_records if record.get("copied")]
    skipped = [record for record in file_records if not record.get("copied")]
    lines = [
        f"# {title}",
        "",
        f"- Created: {manifest['created_at']}",
        f"- Source device: {manifest['source_device']}",
        f"- Source cwd: `{manifest['source_cwd']}`",
        f"- Bundle: `{manifest['bundle_path']}`",
        "",
        "## Handoff Summary",
        "",
        summary.strip(),
        "",
        "## Included Files",
        "",
    ]
    if copied:
        for record in copied:
            lines.append(f"- `{record['bundle_path']}` from `{record['source']}`")
    else:
        lines.append("- No files were copied into this bundle.")
    if skipped:
        lines.extend(["", "## Skipped Files", ""])
        for record in skipped:
            lines.append(f"- `{record['source']}`: {record.get('reason', 'skipped')}")
    lines.extend(
        [
            "",
            "## Resume Prompt",
            "",
            "Read this handoff bundle, inspect any included files under `files/`, "
            "then continue the user's Codex work from the summary above. Ask before "
            "restoring copied files into a live repository unless the user explicitly requested restoration.",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def command_init(args: argparse.Namespace) -> int:
    root = resolve_root(args.root, create=True)
    print(root)
    return 0


def command_create(args: argparse.Namespace) -> int:
    root = resolve_root(args.root, create=True)
    cwd = Path(args.cwd).expanduser().resolve() if args.cwd else Path.cwd().resolve()
    now = dt.datetime.now().astimezone()
    slug = sanitize_slug(args.slug or args.title)
    bundle = root / "handoffs" / f"{now:%Y%m%d-%H%M%S}-{slug}"
    files_root = bundle / "files"
    files_root.mkdir(parents=True, exist_ok=False)

    file_records: list[dict[str, object]] = []
    for include in args.include or []:
        file_records.extend(copy_include(Path(include), cwd, files_root, args.max_file_bytes))

    summary = read_summary(args)
    manifest: dict[str, object] = {
        "schema_version": 1,
        "title": args.title,
        "created_at": now.isoformat(timespec="seconds"),
        "source_device": args.device or platform.node(),
        "source_cwd": str(cwd),
        "bundle_path": str(bundle),
        "workspace_root": str(root),
        "files": file_records,
    }
    (bundle / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    write_handoff_md(bundle / "handoff.md", args.title, summary, manifest, file_records)
    (root / "handoffs" / "latest.txt").write_text(bundle.name + "\n", encoding="utf-8")
    print(bundle)
    return 0


def load_manifest(bundle: Path) -> dict[str, object]:
    manifest_path = bundle / "manifest.json"
    if not manifest_path.exists():
        return {"title": bundle.name, "created_at": "", "bundle_path": str(bundle)}
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def handoff_dirs(root: Path) -> list[Path]:
    parent = root / "handoffs"
    if not parent.exists():
        return []
    return sorted(
        [path for path in parent.iterdir() if path.is_dir() and (path / "handoff.md").exists()],
        key=lambda path: path.name,
        reverse=True,
    )


def latest_bundle(root: Path) -> Path | None:
    latest_file = root / "handoffs" / "latest.txt"
    if latest_file.exists():
        name = latest_file.read_text(encoding="utf-8").strip()
        candidate = root / "handoffs" / name
        if candidate.exists():
            return candidate
    dirs = handoff_dirs(root)
    return dirs[0] if dirs else None


def command_list(args: argparse.Namespace) -> int:
    root = resolve_root(args.root, create=False)
    for bundle in handoff_dirs(root)[: args.limit]:
        manifest = load_manifest(bundle)
        print(f"{bundle.name}\t{manifest.get('created_at', '')}\t{manifest.get('title', '')}")
    return 0


def command_show(args: argparse.Namespace) -> int:
    root = resolve_root(args.root, create=False)
    if args.name:
        bundle = root / "handoffs" / args.name
    else:
        bundle = latest_bundle(root)
    if not bundle or not bundle.exists():
        eprint("No handoff bundle found.")
        return 1
    handoff = bundle / "handoff.md"
    if args.path_only:
        print(handoff)
    else:
        print(handoff.read_text(encoding="utf-8"))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", help="OneDrive codex-sync root. Defaults to env/OneDrive discovery.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init", help="Create workspace folders and print root.")
    init_parser.set_defaults(func=command_init)

    create_parser = subparsers.add_parser("create", help="Create a timestamped handoff bundle.")
    create_parser.add_argument("--title", required=True)
    create_parser.add_argument("--slug")
    create_parser.add_argument("--summary")
    create_parser.add_argument("--summary-file")
    create_parser.add_argument("--cwd")
    create_parser.add_argument("--device")
    create_parser.add_argument("--include", action="append", default=[])
    create_parser.add_argument("--max-file-bytes", type=int, default=50 * 1024 * 1024)
    create_parser.set_defaults(func=command_create)

    list_parser = subparsers.add_parser("list", help="List recent handoff bundles.")
    list_parser.add_argument("--limit", type=int, default=20)
    list_parser.set_defaults(func=command_list)

    show_parser = subparsers.add_parser("show", help="Print a handoff bundle.")
    show_parser.add_argument("--latest", action="store_true", help="Show the latest handoff. This is the default.")
    show_parser.add_argument("--name", help="Specific bundle directory name under handoffs/.")
    show_parser.add_argument("--path-only", action="store_true")
    show_parser.set_defaults(func=command_show)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if getattr(args, "summary", None) and getattr(args, "summary_file", None):
        parser.error("Use only one of --summary or --summary-file.")
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
