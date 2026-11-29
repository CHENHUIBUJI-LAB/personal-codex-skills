---
name: aigc-multi-detector
description: Compare third-party AI-written-text detector outputs for user-authorized text and explain uncertainty. Use for detector comparisons, not to optimize writing to evade detection.
---

# Aigc Multi Detector

The script submits text to external sites. Before running it, identify the intended sites and get the user's explicit authorization to send that text to those sites. Do not transmit confidential or unpublished work just because the script is installed. Do not iterate edits to hit a detection threshold or present a detector score as authorship evidence.

## Quick Start

Use this skill to run the bundled detector script and produce a structured report with:
- per-site outcomes (`score`, `label`, `status`, `errors`)
- cross-site consensus statistics
- practical writing improvements to increase specificity and authenticity

Use this workflow:
1. Load bundled runtimes with `load_workspace_dependencies`.
2. Ensure Playwright browser binaries exist (one-time setup).
3. Run the detector script with text input.
4. Return results for each site plus a merged recommendation section.

## Run The Script

PowerShell template:

```powershell
$deps = load_workspace_dependencies
$skillPath = '<absolute directory of the SKILL.md you are reading>'
$env:NODE_PATH = $deps.nodePackagesPath
& $deps.nodePath (Join-Path $skillPath "scripts\\run_aigc_multi_check.cjs") --input-file "D:\path\to\content.txt" --site zerogpt,quillbot
```

Run with inline text:

```powershell
$deps = load_workspace_dependencies
$skillPath = '<absolute directory of the SKILL.md you are reading>'
$env:NODE_PATH = $deps.nodePackagesPath
& $deps.nodePath (Join-Path $skillPath "scripts\\run_aigc_multi_check.cjs") --text "Paste an authorized sample here" --site zerogpt,quillbot
```

Optional flags:
- `--site zerogpt,quillbot` to run a subset
- `--config <path>` to use custom site selectors
- `--output-json <path>` to save machine-readable output
- `--json` to print JSON instead of the readable report
- `--headful` to debug live browser behavior

## One-Time Browser Install

If Playwright reports missing browser binaries, install Chromium once:

```powershell
$deps = load_workspace_dependencies
$env:NODE_PATH = $deps.nodePackagesPath
& $deps.nodePath (Join-Path $deps.nodePackagesPath "playwright\\cli.js") install chromium
```

## Output Contract

Return:
1. Input stats (`words`, `characters`, sentence roughness hints).
2. Site-by-site status, including failures (do not hide failed sites).
3. Consensus score and variance across successful detectors.
4. At least 3 concrete rewrite suggestions tied to observed detector patterns.
5. A short caution that detector outputs are probabilistic and should not be treated as sole evidence.
6. A web link for each detector result (report link when available, otherwise detector page URL).

## Editing Site Definitions

Default sites are configured in:
- `references/sites.default.json`

When website UI changes:
1. Update selectors for input, submit, and result blocks.
2. Update `scorePatterns` if score phrasing changed.
3. Re-run on a short sample and confirm parsed score still appears.

## Failure Handling

If a site blocks automation (captcha, geo restrictions, anti-bot):
1. Mark that site as failed with the raw reason.
2. Continue other sites and produce partial consensus.
3. Recommend rerunning in `--headful` mode for manual verification.

## Resources
- Script: `scripts/run_aigc_multi_check.cjs`
- Site config: `references/sites.default.json`
