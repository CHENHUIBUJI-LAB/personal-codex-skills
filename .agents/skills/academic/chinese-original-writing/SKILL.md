---
name: chinese-original-writing
description: Chinese source-grounded writing and revision workflow for essays, reports, reflections, applications, and other Chinese prose that should sound specific, natural, and attributable to the user. Use for drafting from notes, evidence maps, originality and voice revision, citation and claim checks, and explicitly requested explainable AIGC-risk proxy reports. Do not use to bypass detectors, guarantee an "undetectable" result, treat proxy scores as authorship evidence, or submit work the user did not author.
---

# Chinese Original Writing

## Core Boundary

Use this skill to help the user produce better Chinese writing from their own notes, sources, memories, course materials, observations, interview material, data, or draft text.

Do not optimize against AI detectors, promise to pass GPTZero or any detector, or run a loop whose stopping condition is "AI not detected." Detectors are noisy classifiers and can create brittle editing incentives. If the user asks for detector evasion, redirect to an originality, attribution, and naturalness workflow.

If the user provides an external detector result, acknowledge that the local scanner is not comparable to that detector. Do not call local scan output "passed" or "failed." Treat the detector result as a prompt to improve provenance, specificity, and authorial ownership.

When the user explicitly asks for an AIGC-style risk report, the optional local proxy below may describe explainable writing signals and produce a calibrated report. Keep it separate from external detector results and never iterate edits toward a target score.

## Workflow

1. Establish authorship inputs before drafting:
   - Ask for the assignment prompt, target length, required sources, rubric, and submission format when missing.
   - Ask for the user's notes, stance, examples, memories, class discussion points, readings, data, or rough outline.
   - For course reflections, ask for at least three concrete lecture details, one point the user found confusing, one point they genuinely agreed or disagreed with, and any phrasing from their own notes.
   - If the user has no source material, produce a planning scaffold and questions first instead of a finished submit-ready answer.

2. Build a traceable writing plan:
   - Extract the thesis, major claims, source evidence, and personal observations into an evidence map.
   - Mark unsupported claims as `needs evidence`.
   - Separate the user's original view from cited material and general background.

3. Draft in the user's voice:
   - Prefer concrete subject matter, local details, cause-effect reasoning, and varied sentence lengths.
   - Keep discipline-specific terms when required by the assignment.
   - Avoid generic praise, slogan-like summaries, inflated symbolism, vague authority phrases, and template transitions.

4. Revise through bounded passes:
   - **Content pass:** check whether each paragraph advances the thesis and uses evidence.
   - **Structure pass:** improve paragraph order and transitions.
   - **Voice pass:** align tone with the user's notes and natural Chinese expression.
   - **Sentence pass:** reduce repetition, stock phrases, empty parallelism, and mechanical connectors.
   - **Integrity pass:** verify facts, citations, quotation handling, and any AI-use disclosure requirements.

5. Deliver useful artifacts:
   - Provide the revised draft.
   - Include a short revision log when the task involves substantial rewriting.
   - List remaining evidence gaps or citation questions.
   - When appropriate, give the user 3-6 targeted questions that would make the next revision more personally grounded.

## Detector-Result Workflow

When the user reports that GPTZero or another external detector flagged the text:

1. State that the local style scanner only checks explainable writing signals and cannot predict external detector output.
2. Identify likely textual causes without claiming certainty: polished paragraph symmetry, weak provenance, generic evaluation claims, insufficient personal or source-specific detail, or text that reads like a complete synthetic summary.
3. Ask for additional user-owned material before rewriting again: rough notes, lecture moments, exact paper figures discussed, a sentence the user would naturally say, or the user's real uncertainty.
4. Revise toward verifiable authorship: add concrete details, preserve uneven but honest reasoning, mark any remaining evidence gaps, and avoid adding fake anecdotes or artificial errors.
5. Report the local scan as "revision signals," not as a pass/fail judgment.

## Local Style Scan

For long Chinese drafts, run the local scanner before or after revision:

```bash
python scripts/zh_style_scan.py path/to/draft.txt
```

Use the findings as editing prompts only. Do not treat the score as an AI-detection result.
Even when the scanner returns zero findings, external detectors may still flag the text. In that case, use `Detector-Result Workflow` instead of repeating style-only rewrites.

## Optional Formal-Risk Proxy

Use the local proxy only when the user explicitly requests an AIGC-style risk report, PaperPass-like diagnostics, or a comparison of formal-writing signals:

```bash
python scripts/formal_aigc_score.py path/to/draft.docx --report risk-report.md --json-out risk-result.json
```

The proxy is a heuristic writing-control model informed by a small formal-writing calibration set. It is not PaperPass, GPTZero, a detector verdict, or evidence about authorship. Read [profiles and exclusions](references/aigc-proxy/profiles.md) to choose or check the document profile, [calibration notes](references/aigc-proxy/calibration.md) before interpreting scores, and [report fields](references/aigc-proxy/report_fields.md) for metric definitions. Keep length compliance separate, whitelist stable project terminology when it distorts repetition analysis, and use paragraph/sentence findings for bounded revisions rather than whole-document optimization.

## References

- Read `references/writing-workflow.md` for the detailed drafting and revision procedure.
- Read `references/style-checklist.md` when the user specifically asks to reduce "AI味", "AIGC痕迹", template language, or unnatural Chinese.
- Read `references/detector-guidance.md` before using any AI-text detector or discussing detector results.
- Read `references/aigc-proxy/profiles.md`, `calibration.md`, and `report_fields.md` under the same directory before running or explaining the optional formal-risk proxy.

## External Tools

The user may mention tools such as Hello-SimpleAI/chatgpt-comparison-detection, Humanizer-zh, natural-chinese-protocol, AIGC_text_detector, GPTZero, or similar services.

Use them only as optional diagnostics or style references when appropriate, and only after checking current setup and privacy implications. Never make them the target function for iterative evasion, and never claim that a detector score proves human authorship.
