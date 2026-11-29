---
name: paperpass-aigc-formal-writing
description: Detect, explain, and revise Chinese formal writing against PaperPass-like AIGC-style risk with document-type profiles, length-aware reporting, template exclusion, and terminology-safe repetition analysis. Use for papers, theses, project applications, reports, official writing, and other formal Chinese prose when the user wants scoring, diagnosis, comparison, or detector-informed revision.
---

# PaperPass AIGC Formal Writing

Use this skill to evaluate, report on, and revise Chinese formal prose under AIGC-style detector pressure without making the writing inappropriately casual.

Default target: **PaperPass-like AIGC risk**. Use GPTZero-style diagnosis only when the user explicitly names GPTZero or provides its sentence-level explanations.

## Core Rule

Do not treat "formal", "technical", or "impersonal" as defects by themselves. In formal Chinese writing, those are often required. Reduce detector risk by improving specificity, evidence distribution, sentence rhythm, and local judgment, not by turning the prose into chatty speech.

## Workflow

1. Identify or auto-detect the document type:
   - academic review/course paper
   - thesis or dissertation section
   - formal report
   - application/statement
   - official or institutional writing
2. Score the current draft or pasted passage with `scripts/formal_aigc_score.py`. Use `--doc-type` when auto-detection is uncertain.
3. Keep length compliance separate from AIGC-style risk. Supply `--target-min` or `--target-max` only when the task has an actual length requirement.
4. For DOCX, include table text by default. Exclude recognized fixed application-template instructions by default; use `--include-template` only for diagnostics.
5. Whitelist necessary domain terms with repeated `--term-whitelist` options when they dominate repetition statistics.
6. Diagnose the top risk cluster:
   - low concrete/technical anchor density
   - overly fragmented short-sentence flow
   - overlong smooth sentences
   - generic formal conclusion language
   - repeated section/paragraph patterns
   - local red-flag paragraphs where theory names, English terms, author-year openings, and if-then transitions cluster
   - detector-specific mismatch such as GPTZero penalizing necessary academic formality
7. Rewrite locally first. Avoid whole-document rewrites unless the structure itself is the problem.
8. Generate a detailed report when the user asks for detection, audit, comparison, or evidence.
9. Re-score. Compare against both the proxy score and the document's real purpose.
10. For DOCX deliverables, render and visually inspect pages before final delivery if the documents skill is available.

## PaperPass-Calibrated Signals

The local PaperPass proxy was calibrated from five Chinese formal-paper versions:

| Version | PaperPass AIGC |
| --- | ---: |
| GPTZero目标版 | 14.07 |
| 综述特征重写版 | 18.26 |
| 学术平衡版 | 41.09 |
| 技术对齐版 | 48.39 |
| 毕业论文风格版 | 59.81 |

Observed direction for the original academic-paper calibration set:

- PaperPass did **not** punish English terms, parentheses, or formal structure in the same way GPTZero did.
- Lower PaperPass scores appeared when the text had enough concrete anchors, English/abbreviation markers, and stable but not fragmented sentence rhythm.
- Higher PaperPass scores appeared with low specificity, short fragmented sentences, weak anchor density, generic sections, or repeated formal prose patterns.
- Even in low-score versions, PaperPass may mark isolated paragraphs red when several high-risk local features cluster in one paragraph.

Local red-flag clusters:

- several English theory names or acronyms in one paragraph
- a paragraph opening with `Author et al. (year) proposed...`
- "如果/则/因此/这样一来/可以被放入同一框架" chains
- multiple classic effects listed in one sentence without condition differences
- abstract theory discussion without a concrete task, metric, or alternative explanation

## Writing Strategy

Prefer these moves:

- Start from a concrete object, study, task, metric, case, or observed limitation.
- Keep formal wording, but add scoped judgment: "这一点限制了...", "这里需要区分...", "这个结果更适合说明...".
- Distribute citations and technical anchors across paragraphs instead of clustering them in one sentence.
- Keep necessary terms and acronyms, but tie them to the sentence's claim.
- Use explicit limits: task condition, population, measurement index, model assumption, data type, or alternative explanation.
- Vary paragraph openings. Do not repeatedly begin with "因此", "同时", "这一框架", "综合而言", "本文认为".
- Let some paragraphs proceed by material order rather than abstract transition words.
- After the whole-document score looks good, inspect the top local red-flag paragraphs and rewrite only those paragraphs.

Avoid these moves:

- Making a formal paper conversational just to lower a score.
- Adding fake personal anecdotes or unsupported first-person claims.
- Removing necessary terminology from technical writing.
- Padding with generic "重要意义 / 未来展望 / 理论框架 / 深入理解" prose.
- Overusing three-part lists, smooth summary sentences, or identical section logic.
- Optimizing for GPTZero when PaperPass is the user's actual detector.

## Detector-Specific Notes

PaperPass-like target:

- Keep formal style.
- Maintain technical anchors and measured specificity.
- Avoid fragmented sentence flow and generic formal filler.
- Do not overreact to "impersonal tone".

GPTZero-like target:

- GPTZero may penalize legitimate academic features: impersonal tone, technical jargon, polished structure, and mechanical precision.
- Use GPTZero feedback only as a sentence-level diagnostic, not as a general standard for formal writing quality.
- If GPTZero labels a correct formal review as AI because it is formal, do not degrade the document just to satisfy it.

## Scoring Script

Run:

```powershell
python C:\Users\Administrator\.codex\skills\paperpass-aigc-formal-writing\scripts\formal_aigc_score.py <file-or-folder>
```

Direct passage detection:

```powershell
python C:\Users\Administrator\.codex\skills\paperpass-aigc-formal-writing\scripts\formal_aigc_score.py --text "待检测文段"
```

Pipe text through stdin:

```powershell
Get-Content input.txt -Raw | python C:\Users\Administrator\.codex\skills\paperpass-aigc-formal-writing\scripts\formal_aigc_score.py --stdin
```

Write detailed reports:

```powershell
python C:\Users\Administrator\.codex\skills\paperpass-aigc-formal-writing\scripts\formal_aigc_score.py input.docx --report report.md --json-out report.json
```

Document-type and length-aware scoring:

```powershell
python C:\Users\Administrator\.codex\skills\paperpass-aigc-formal-writing\scripts\formal_aigc_score.py input.docx --doc-type application --target-max 8000
```

Protect necessary terminology from repetition analysis:

```powershell
python C:\Users\Administrator\.codex\skills\paperpass-aigc-formal-writing\scripts\formal_aigc_score.py input.docx --doc-type thesis --term-whitelist "细胞类型" --term-whitelist "转录本结构"
```

Supported inputs:

- `.docx`
- `.txt`
- `.md`
- a folder containing those files

Document profiles:

- `academic-paper`
- `thesis`
- `application`
- `report`
- `official`
- `general`
- `auto` (default)

Length is not part of the AIGC-style score. When a real word or character limit exists, the report shows it under `Length Compliance`. Repetition risk uses repeated eight-character spans and duplicate sentences rather than raw four-character repetition; the latter remains an informational metric. For profile definitions and exclusions, read `references/profiles.md`.

Interpretation:

- `0-20`: low PaperPass-style risk
- `20-40`: moderate, usually acceptable with small edits
- `40-60`: elevated; revise the highest risk cluster
- `60+`: high; likely structural or style-distribution problem

For short text under 800 Chinese characters, treat the score as noisy. In short-passage mode, use the whole-document proxy only as context; prioritize `Local red-flag paragraphs`, `Top sentence-level risk candidates`, and the specific risk components. Never recommend expansion merely to improve a score.

The script reports two levels:

- `PaperPass-like proxy`: whole-document risk.
- `Local red-flag paragraphs`: paragraphs likely to be marked despite a low whole-document score.
- `Top sentence-level risk candidates`: individual sentences most likely to drive local highlights.
- `Overall Metrics` and `Risk Components` in Markdown reports.
- `Length Compliance`, reported separately and never included in the style-risk score.

If these conflict, preserve the whole-document strategy and revise only the local red-flag paragraph.

For report field definitions, read `references/report_fields.md` when needed.

## Output Pattern

When reporting, include:

1. Real detector scores provided by the user.
2. Local proxy score and the top 3 risk clusters.
3. Local red-flag paragraphs, if any.
4. A short diagnosis in normal language.
5. A revision plan that preserves the document's formal role.
6. The revised file or revised passage.

Do not claim the proxy predicts a detector exactly. It is a writing-control instrument, not a guarantee.
