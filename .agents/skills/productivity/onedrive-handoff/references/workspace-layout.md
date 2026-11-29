# OneDrive Handoff Workspace Layout

Default root: `D:\onedrive_chenhui\OneDrive\codex-sync`

The helper script can also resolve the root from `CODEX_ONEDRIVE_SYNC_ROOT` or OneDrive environment variables.

```text
codex-sync/
  handoffs/
    latest.txt
    YYYYMMDD-HHMMSS-title/
      handoff.md
      manifest.json
      files/
  inbox/
  archive/
```

Use `handoffs/` for timestamped transfer bundles. Use `inbox/` for files the user manually drops for Codex to inspect. Use `archive/` only for old bundles that should remain synced but out of the normal list. Any existing `skills/` directory is legacy; update skills in the Git repository.

Each bundle should be understandable without hidden chat state. The receiving Codex should be able to read `handoff.md`, inspect copied files, and continue with the included resume prompt.
