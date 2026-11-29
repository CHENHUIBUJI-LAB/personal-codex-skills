---
name: onedrive-handoff
description: Create, read, and manage OneDrive-based Codex handoff bundles for moving conversation context, task state, and selected files between different devices. Use when the user wants to continue a Codex thread on another computer, sync Codex work through OneDrive, package a current conversation for later, recover the latest handoff, or transfer small project artifacts without relying on Codex's local thread storage.
---

# OneDrive Handoff

## Overview

Use OneDrive as a portable handoff layer for Codex. This skill creates a timestamped bundle containing a human-readable `handoff.md`, a machine-readable `manifest.json`, and optional copied files under a shared OneDrive workspace.

Do not try to copy or modify Codex's private local session database. Prefer explicit handoff bundles: they are readable, reviewable, and safe to resume from on another device.

## Workspace

Run these examples from the directory containing this `SKILL.md`. On Windows, prefer `scripts/onedrive_handoff.ps1`; it searches `CODEX_HANDOFF_PYTHON`, Codex's bundled runtime, then system Python. Use `python scripts/onedrive_handoff.py` directly when a working Python 3 is already available.

Root selection order:

1. `CODEX_ONEDRIVE_SYNC_ROOT`
2. `$env:OneDrive\codex-sync`
3. `$env:OneDriveConsumer\codex-sync`
4. `$env:OneDriveCommercial\codex-sync`
5. `D:\onedrive_chenhui\OneDrive\codex-sync`
6. `D:\onedrive_chenhui\codex-sync`

Initialize or locate the workspace:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/onedrive_handoff.ps1 init
```

The workspace layout is documented in `references/workspace-layout.md`.

## Create A Handoff

When the user asks to sync, package, continue elsewhere, or leave a checkpoint:

1. Write a concise summary for the next Codex instance.
2. Include: user goal, current status, important decisions, relevant paths, files changed/read, commands run, verification results, blockers, and a copy-pastable resume prompt.
3. Exclude secrets, tokens, credentials, private keys, `.env` files, browser/session cookies, large dependency folders, and caches.
4. Copy only the files needed to resume. Do not copy an entire repository unless the user explicitly asks.
5. Run `create`, passing either `--summary` or `--summary-file` and optional `--include` paths.

Example:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/onedrive_handoff.ps1 create `
  --title "resume codex thread on lab PC" `
  --summary-file D:\path\to\handoff-draft.md `
  --cwd D:\codex `
  --include D:\codex\important-file.py
```

If using `--summary` directly, keep shell quoting simple. For multi-paragraph summaries, prefer a temporary summary file or let the script create a template and then edit the generated `handoff.md`.

## Resume From Another Device

On the receiving device:

1. Make sure OneDrive has synced the `codex-sync` workspace.
2. Use the current skill from the personal Git repository. Work from the directory containing this `SKILL.md` when invoking the relative script commands.
3. Run:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/onedrive_handoff.ps1 list
powershell -ExecutionPolicy Bypass -File scripts/onedrive_handoff.ps1 show --latest
```

Read `handoff.md`, inspect any copied files under `files/`, and continue from the included resume prompt. Ask before applying copied files into a live repo unless the user explicitly requested restoration.

## Maintain The Skill Copy

Maintain this skill in the personal Git repository. `codex-sync\skills\onedrive-handoff` is a legacy copy, not a source for further edits. Handoff bundles themselves still use OneDrive.

## Command Reference

```powershell
# Create folders and print the resolved workspace root
powershell -ExecutionPolicy Bypass -File scripts/onedrive_handoff.ps1 init

# Create a handoff bundle
powershell -ExecutionPolicy Bypass -File scripts/onedrive_handoff.ps1 create --title "short title" --summary "short summary"

# Include one or more files or small directories
powershell -ExecutionPolicy Bypass -File scripts/onedrive_handoff.ps1 create --title "checkpoint" --summary-file .\draft.md --include .\src --include .\notes.md

# List recent handoffs
powershell -ExecutionPolicy Bypass -File scripts/onedrive_handoff.ps1 list

# Print the latest handoff.md
powershell -ExecutionPolicy Bypass -File scripts/onedrive_handoff.ps1 show --latest
```
