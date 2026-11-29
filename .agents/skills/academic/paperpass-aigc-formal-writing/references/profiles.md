# Document Profiles and Exclusions

Use profiles to compare a text with the conventions of its actual genre. These profiles are heuristic writing-control baselines, not independently calibrated detector models.

## Profiles

- `academic-paper`: journal articles, course papers, literature reviews, and research essays. Expects distributed citations and concrete research anchors; tolerates longer analytical sentences.
- `thesis`: dissertations and thesis chapters. Tolerates sustained terminology and repeated section vocabulary; checks long-span and sentence-level reuse instead of ordinary term recurrence.
- `application`: research proposals and grant applications. Expects concrete samples, tasks, milestones, decision rules, and feasibility evidence. Fixed form instructions are excluded by default.
- `report`: analytical, evaluation, investigation, and technical reports. Gives more latitude to short operational sentences and does not require English terminology.
- `official`: institutional notices, requests, circulars, and policy-style prose. Formality and repeated institutional nouns are not treated as defects by themselves.
- `general`: fallback for formal prose that does not match another profile.

## Length

Length is a task-compliance property, not an AIGC-style property. The score never rewards padding or penalizes a long document merely for being long. Use `--target-min` and `--target-max` only when the assignment or form gives a real requirement.

## Template Text

For `application`, the preprocessor excludes recognized lines such as fixed instructions, word-limit notices, and bracketed descriptions of required sections. Use `--include-template` to audit the raw form, not for ordinary author-text diagnosis.

## Terminology

Necessary terminology should remain stable. Use `--term-whitelist` for project-specific terms that recur inside long phrases. The script retains raw four-character repetition as a descriptive metric but bases repetition risk on repeated eight-character spans and duplicate sentences.

## DOCX Scope

DOCX table text is included by default because forms, applications, and reports often place substantive text in tables. Use `--exclude-tables` only when tables contain administrative metadata rather than prose under review.

An application may contain a bibliography inside an early section and then continue with research content. Reference entries are excluded only until the next recognized numbered section, appendix, supplementary-material heading, or acknowledgements heading; the rest of the document remains in scope.
