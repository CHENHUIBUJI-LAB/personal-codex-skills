# Detector Guidance

AI-text detectors are classifiers, not proof of authorship. Treat them as noisy diagnostics that can produce false positives and false negatives, especially across languages, polished academic style, translated text, formulaic assignments, and short samples.

## Allowed Use

- Use detector output to start a quality review conversation.
- Look for concrete issues the detector may correlate with: generic phrasing, lack of source detail, repetitive sentence rhythm, unsupported claims, and overly smooth structure.
- Compare multiple signals only as rough context, not as a verdict.
- Keep user privacy in mind before sending text to external services.

## Disallowed Use

- Do not run repeated detector/humanizer loops until a detector says "human."
- Do not promise that text is undetectable.
- Do not remove disclosure, citations, or authorship context to manipulate detection.
- Do not help a user submit work they did not meaningfully author as if it were entirely theirs.

## If the User Provides Detector Results

Respond with:

1. A caveat that the result is not proof.
2. A review of specific textual issues.
3. A revision plan based on originality, evidence, and voice.
4. A request for user notes or examples if the draft is too generic.

Do not defend a local scan by saying the text "passed." A local style scan checks only known surface patterns. If an external detector flags the text, say plainly that the earlier scan was too narrow and shift to provenance repair.

## Provenance Repair

Use this when a detector result conflicts with a clean local style scan:

- Ask for raw notes, messy draft fragments, class memories, paper figures, exact methods, or personal reactions.
- Replace generic evaluation with checkable detail.
- Preserve the user's real uncertainty or partial disagreement.
- Add a revision log showing how the user's materials shaped the text.
- Do not add fake anecdotes, deliberate mistakes, or irrelevant quirks.

## Tool Notes

- Hello-SimpleAI/chatgpt-comparison-detection and AIGC_text_detector can be useful for research or local diagnostics if installed, but they should not be used as pass/fail gates.
- Humanizer-zh and natural Chinese style protocols can provide useful style checklists, but their rules must be applied with context rather than blindly rewriting every sentence.
- `scripts/formal_aigc_score.py` is an optional local formal-risk proxy calibrated from a small set of Chinese writing examples. Use it only when the user requests that diagnostic. Report it as a proxy with document-profile assumptions, keep length compliance separate, and use its paragraph/sentence findings to guide bounded revisions. Never treat the proxy score as a detector result or iterate until it reaches a chosen value.
