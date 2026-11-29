#!/usr/bin/env python3
"""Flag revision signals in Chinese prose.

This is a writing-quality helper, not an AI detector.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PatternRule:
    label: str
    pattern: str
    suggestion: str
    weight: int = 1


RULES = [
    PatternRule("template_transition", r"(综上所述|总的来说|总体而言|不可否认的是|毋庸置疑)", "Replace stock transitions with a concrete logical relation."),
    PatternRule("inflated_value", r"(重要意义|深刻体现|充分彰显|时代价值|里程碑意义|深远影响)", "Name the specific consequence instead of using abstract praise."),
    PatternRule("vague_authority", r"(相关研究表明|有研究指出|众所周知|学界普遍认为)", "Add a citation or rewrite as a limited observation."),
    PatternRule("rhetorical_pair", r"不仅[^。！？\n]{0,40}(而且|还|更)[^。！？\n]{0,60}", "Check whether the paired structure adds real logic or only rhetorical polish."),
    PatternRule("slogan_certainty", r"(必将|必然|一定会|充分说明|有力证明)", "Soften or support absolute claims with evidence."),
    PatternRule("multi_dimension", r"(多维度|全方位|系统性|整体性|赋能|协同推进)", "Use concrete actors, actions, and outcomes."),
    PatternRule("empty_importance", r"(具有重要的现实意义|具有十分重要的意义|值得我们深入思考)", "Explain what changes for whom and why it matters."),
    PatternRule("ai_cliche", r"(在当今社会|随着时代的发展|在全球化背景下|在信息化时代)", "Open with the actual topic instead of a broad scene-setter."),
]


def split_sentences(text: str) -> list[tuple[int, str]]:
    pieces: list[tuple[int, str]] = []
    start = 0
    for match in re.finditer(r"[。！？\n]+", text):
        end = match.end()
        sentence = text[start:end].strip()
        if sentence:
            pieces.append((start, sentence))
        start = end
    tail = text[start:].strip()
    if tail:
        pieces.append((start, tail))
    return pieces


def line_col(text: str, offset: int) -> tuple[int, int]:
    line = text.count("\n", 0, offset) + 1
    last_newline = text.rfind("\n", 0, offset)
    col = offset + 1 if last_newline == -1 else offset - last_newline
    return line, col


def scan(text: str) -> dict:
    findings = []
    score = 0
    for rule in RULES:
        for match in re.finditer(rule.pattern, text):
            line, col = line_col(text, match.start())
            excerpt_start = max(0, match.start() - 35)
            excerpt_end = min(len(text), match.end() + 35)
            findings.append(
                {
                    "label": rule.label,
                    "line": line,
                    "column": col,
                    "match": match.group(0),
                    "excerpt": text[excerpt_start:excerpt_end].replace("\n", " "),
                    "suggestion": rule.suggestion,
                    "weight": rule.weight,
                }
            )
            score += rule.weight

    sentences = split_sentences(text)
    long_sentences = []
    for offset, sentence in sentences:
        chinese_chars = re.findall(r"[\u4e00-\u9fff]", sentence)
        if len(chinese_chars) >= 85:
            line, col = line_col(text, offset)
            long_sentences.append(
                {
                    "line": line,
                    "column": col,
                    "length": len(chinese_chars),
                    "excerpt": sentence[:90],
                    "suggestion": "Consider splitting this sentence or making the logic more explicit.",
                }
            )

    repeated_starts = {}
    for _, sentence in sentences:
        prefix = re.sub(r"\s+", "", sentence[:8])
        if len(prefix) >= 4:
            repeated_starts[prefix] = repeated_starts.get(prefix, 0) + 1
    repeated = [{"prefix": key, "count": value} for key, value in repeated_starts.items() if value >= 3]

    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    first_person_markers = len(re.findall(r"(我|自己|对我来说|让我|我的|我们)", text))
    uncertainty_markers = len(re.findall(r"(可能|比较|有点|不太|未必|其实|但|不过|如果|我觉得|我意识到)", text))
    concrete_markers = len(
        re.findall(
            r"([A-Za-z][A-Za-z0-9-]{2,}|[A-Z]{2,}|[0-9]+|图\s*[0-9]|Figure\s*[0-9]|Fig\.\s*[0-9]|CRISPR|Ribo-seq|TRAP|单细胞|光遗传)",
            text,
        )
    )
    paragraph_sentence_counts = []
    for para in paragraphs:
        paragraph_sentence_counts.append(len(split_sentences(para)))

    provenance_flags = []
    if len(text) >= 800 and first_person_markers < 4:
        provenance_flags.append("Few first-person or ownership markers for a reflective Chinese text.")
    if len(text) >= 800 and concrete_markers < 6:
        provenance_flags.append("Few concrete method/source/detail markers; add user notes or evidence.")
    if len(text) >= 800 and uncertainty_markers < 4:
        provenance_flags.append("Little uncertainty or friction; reflective writing may sound too smooth.")
    if paragraph_sentence_counts and len(set(paragraph_sentence_counts)) == 1 and len(paragraph_sentence_counts) >= 4:
        provenance_flags.append("Paragraphs have very similar sentence counts; consider more natural emphasis.")

    revision_signal_score = score + len(long_sentences) + len(repeated) + len(provenance_flags)

    return {
        "summary": {
            "not_detector": True,
            "characters": len(text),
            "paragraphs": len(paragraphs),
            "sentences": len(sentences),
            "pattern_hits": len(findings),
            "long_sentences": len(long_sentences),
            "repeated_sentence_prefixes": len(repeated),
            "provenance_flags": len(provenance_flags),
            "revision_signal_score": revision_signal_score,
            "note": "This is not an AI detector and has no pass/fail meaning. Use results as revision prompts only.",
        },
        "findings": findings,
        "long_sentences": long_sentences,
        "repeated_sentence_prefixes": repeated,
        "provenance_diagnostics": {
            "first_person_markers": first_person_markers,
            "uncertainty_markers": uncertainty_markers,
            "concrete_detail_markers": concrete_markers,
            "paragraph_sentence_counts": paragraph_sentence_counts,
            "flags": provenance_flags,
            "if_external_detector_flags": [
                "Do not repeat surface rewrites.",
                "Collect raw user notes, class memories, exact source details, and real uncertainty.",
                "Revise toward provenance, specificity, and citation quality.",
            ],
        },
    }


def render_markdown(result: dict) -> str:
    lines = ["# Chinese Style Scan", ""]
    for key, value in result["summary"].items():
        lines.append(f"- {key}: {value}")
    lines.append("")

    if result["findings"]:
        lines.append("## Pattern Findings")
        for item in result["findings"]:
            lines.append(f"- line {item['line']}: `{item['match']}` ({item['label']})")
            lines.append(f"  suggestion: {item['suggestion']}")
            lines.append(f"  excerpt: {item['excerpt']}")
        lines.append("")

    if result["long_sentences"]:
        lines.append("## Long Sentences")
        for item in result["long_sentences"]:
            lines.append(f"- line {item['line']}: {item['length']} Chinese chars")
            lines.append(f"  excerpt: {item['excerpt']}")
        lines.append("")

    if result["repeated_sentence_prefixes"]:
        lines.append("## Repeated Sentence Prefixes")
        for item in result["repeated_sentence_prefixes"]:
            lines.append(f"- `{item['prefix']}`: {item['count']} times")
        lines.append("")

    diagnostics = result["provenance_diagnostics"]
    lines.append("## Provenance Diagnostics")
    lines.append(f"- first_person_markers: {diagnostics['first_person_markers']}")
    lines.append(f"- uncertainty_markers: {diagnostics['uncertainty_markers']}")
    lines.append(f"- concrete_detail_markers: {diagnostics['concrete_detail_markers']}")
    if diagnostics["flags"]:
        for flag in diagnostics["flags"]:
            lines.append(f"- flag: {flag}")
    else:
        lines.append("- flags: none")
    lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Flag generic Chinese writing patterns.")
    parser.add_argument("path", nargs="?", help="Text file to scan. Reads stdin when omitted.")
    parser.add_argument("--json", action="store_true", help="Output JSON instead of Markdown.")
    args = parser.parse_args()

    if args.path:
        text = Path(args.path).read_text(encoding="utf-8-sig")
    else:
        text = sys.stdin.read().lstrip("\ufeff")
    text = text.encode("utf-8", "ignore").decode("utf-8")

    result = scan(text)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(render_markdown(result), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
