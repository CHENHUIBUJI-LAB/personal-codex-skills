# Detection Report Fields

Use this reference when interpreting `formal_aigc_score.py --report` or `--json-out`.

## Overall

- `PaperPass-like proxy`: profile-adjusted whole-document writing-control risk. The academic-paper profile is informed by the local calibration examples; other profiles are heuristic genre adjustments, not exact detector predictions.
- `level`: low, moderate, elevated, or high.
- `document_type`: selected or auto-detected genre profile.
- `Short-passage warning`: appears when the analyzed text has fewer than 800 Chinese body characters. In that case, read the whole-document score as noisy and rely more on local paragraph/sentence diagnostics.
- `Length Compliance`: optional task-length check. It is never included in the AIGC-style score.

## Overall Metrics

- `body_cn`: Chinese body-character count after removing headings, references, and obvious front matter.
- `sentences`: detected sentence count.
- `sent_mean`: average Chinese characters per sentence.
- `sent_std`: standard deviation of sentence length.
- `sent_cv`: sentence-length coefficient of variation.
- `period_k`: Chinese periods per 1000 Chinese body characters.
- `comma_k`: commas per 1000 Chinese body characters.
- `english_k`: English-like tokens per 1000 Chinese body characters.
- `paren_k`: parentheses per 1000 Chinese body characters.
- `anchor_k`: concrete anchor terms per 1000 Chinese body characters.
- `number_k`: numeric tokens per 1000 Chinese body characters.
- `citation_k`: bracketed citations or author-year-like references per 1000 Chinese body characters.
- `academic_k`: academic marker density.
- `generic_k`: generic formal phrase density.
- `mechanical_precision_k`: mechanical explanation-template density.
- `repeated_4gram`: repeated four-character sequence ratio.
- `repeated_8gram`: repeated eight-character sequence ratio after applying the terminology whitelist.
- `duplicate_sentence_ratio`: normalized exact-sentence reuse ratio.

## Risk Components

- `specificity_marker`: combined density of concrete anchors, numbers, and citations.
- `specificity_low`: insufficient concrete evidence or task detail relative to the selected document profile.
- `fragmented`: short fragmented sentence flow.
- `over_smooth`: overlong or overly smooth sentence flow.
- `generic`: generic academic prose without concrete objects.
- `repetition`: repeated long spans or normalized duplicate sentences; raw four-character recurrence is informational only.
- `formal_shell`: repeated formal explanation shells.

## Local Red-Flag Paragraphs

Paragraph-level scores find passages that may be highlighted even when the whole-document score is low.

Common reasons:

- `局部英文/术语密度高`: too many English theory names or acronyms in one paragraph.
- `括号解释集中`: too many parenthetical explanations locally.
- `抽象理论名或模型变量堆叠`: several abstract theory/model terms clustered.
- `if-then/转承链明显`: many if-then or transition-chain expressions.
- `机械综述壳集中`: repeated "value/significance/framework" explanation shells.
- `泛化正式套话`: generic formal expressions.
- `作者年份式段首`: paragraph starts with author-year formula.
- `经典效应列表化`: several classic effects listed without condition differences.

## Sentence-Level Candidates

Sentence rows are intended for surgical edits. Use them to revise one sentence or split one sentence, not to rewrite the whole document.
