# Calibration Notes

PaperPass observations from the Bayesian brain writing task:

| File label | PaperPass AIGC | Key local traits |
| --- | ---: | --- |
| GPTZero目标版 | 14.07 | High English/parentheses, dense anchors, stable sentence rhythm, low repeated 4-gram |
| 综述特征重写版 | 18.26 | Review-like, high anchors and parentheses, moderate repeated phrasing |
| 学术平衡版 | 41.09 | Formal and smooth, low sentence boundary density, abstract starts |
| 技术对齐版 | 48.39 | Long body, lower anchor density, repeated review shells |
| 毕业论文风格版 | 59.81 | Short fragmented sentences, low English/parentheses, weak technical marker density |

Important contrast:

- GPTZero judged `GPTZero目标版` as 99% AI.
- PaperPass judged the same version as 14.07% AIGC.

Do not merge detector objectives blindly. Ask which detector matters, or default to PaperPass if the user says PaperPass feels more reliable.

PaperPass-risk heuristics:

- Low technical marker density is risky in formal technical writing.
- Very fragmented prose is risky.
- Overlong and overly smooth prose is also risky, but less sharply than GPTZero.
- Generic academic language without concrete anchors is risky.
- Repetition and long body length can raise risk.
- English terms and parentheses are not inherently risky for PaperPass; they may help when they are real anchors.
- Local clustering still matters: a low-total-score version may have red paragraphs if too many English theory names, parentheses, author-year openings, and if-then transitions occur together.

Two newly observed red paragraphs:

1. Theory-boundary paragraph beginning with "同时，贝叶斯脑假说仍需保留理论边界...". It clustered `predictive coding`, `free energy principle`, `fMRI`, `prediction error`, `reliability`, `causal prior`, abstract proof language, and several transition clauses. Revision direction: split the theory names, remove repeated English terms, add a concrete neural-measurement example, and end with a narrower claim.
2. Causal-inference paragraph beginning with "Körding 等人（2007）提出...". It used author-year opening, English model name, `common cause`, if-then logic, and a list of classic effects in one paragraph. Revision direction: start from the integration problem, move citation to bracket form or later in the sentence, split common-cause explanation from effect examples, and add condition differences.

Useful target band for the original Chinese academic-paper calibration set:

- Chinese body length: match assignment; often 2500-3000 for course papers
- Sentence mean: roughly 65-95 Chinese chars
- Sentence CV: roughly 0.48-0.65
- Period density: roughly 8.5-13 per 1000 Chinese chars
- English token density: avoid near-zero in technical topics; do not stuff every sentence
- Parentheses: useful for acronyms and source-like specificity
- Anchor density: keep concrete task/model/metric/source terms distributed across sections
- Paragraph local risk: avoid concentrating more than two major English theory names or more than one classic-effect list in the same paragraph

Do not reuse the original 2500-3000 character band as an AIGC-risk feature for theses, grant applications, reports, or official documents. In the current script, length is a separate compliance check, document-type profiles adjust sentence and specificity expectations, fixed application-template text is excluded by default, and repetition risk is based on long-span or exact-sentence reuse rather than raw four-character recurrence.
