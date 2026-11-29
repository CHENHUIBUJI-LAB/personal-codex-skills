#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET


ANCHOR_TERMS = [
    "Bayesian", "MLE", "McGurk", "SIFI", "fMRI", "ERP", "BOLD", "STS", "VIP", "MSTd",
    "ASD", "BCI", "VR", "prior", "likelihood", "posterior", "causal inference",
    "模型", "机制", "参数", "指标", "范式", "实验", "被试", "变量", "方差", "权重",
    "先验", "似然", "后验", "可靠性", "时间窗", "脑区", "神经元", "皮层",
    "数据", "样本", "方法", "结果", "条件", "限制", "解释", "证据",
]

ACADEMIC_MARKERS = [
    "本文", "研究", "模型", "机制", "范式", "变量", "证据", "结果", "表明",
    "提示", "反映", "对应", "解释", "检验", "条件", "限制", "参数", "层级",
    "不确定性", "可靠性", "因果推断", "行为层面", "实验设计",
]

GENERIC_FORMAL = [
    "重要意义", "重要价值", "关键作用", "理论框架", "深入理解", "提供了新的视角",
    "未来研究", "综上所述", "总体而言", "复杂而精细", "不可忽视", "奠定基础",
]

REVIEW_SHELLS = [
    "在总结", "综述中", "指出", "认为", "强调", "进一步", "这一结果之所以重要",
    "放在一起看", "共同点在于", "转向更难的问题",
]

MECHANICAL_PRECISION = [
    "价值在于", "意义在于", "贡献是", "提供了一套", "转化为可",
    "可以被", "能够被", "不在于", "而在于", "并不是", "而是",
    "更适合用于", "不宜直接", "需要分别", "可计算语言", "中层解释框架",
    "变量分解工具", "参数空间", "共同原因概率", "可测量对象",
]

LOCAL_THEORY_TERMS = [
    "predictive coding", "free energy principle", "prediction error", "causal prior",
    "common cause", "Bayesian causal inference", "fMRI", "reliability",
    "可证伪性", "整体假说", "理论边界", "解释框架", "证明", "预测误差",
    "共同原因", "共同来源", "因果推断模型", "模型变量", "神经变量",
]

LOCAL_CONNECTIVE_PATTERNS = [
    "同时", "因此", "因而", "由此", "若", "如果", "则", "当", "这样一来",
    "进一步", "可以被", "能够将", "不宜直接", "反而会",
]

AUTHOR_YEAR_START_RE = re.compile(
    r"^\s*(?:[A-Za-z][A-Za-zöÖüÜäÄéÉ\-]+|[\u4e00-\u9fff]{2,5})\s*等人?[（(]\d{4}[）)]"
)


DOC_PROFILES: dict[str, dict[str, Any]] = {
    "academic-paper": {
        "label": "学术论文或课程论文",
        "specificity_target": 38.0,
        "sent_mean_low": 48.0,
        "sent_mean_high": 100.0,
        "period_high": 20.0,
        "period_low": 7.0,
        "weights": {"specificity_low": 0.25, "fragmented": 0.17, "over_smooth": 0.20, "generic": 0.15, "repetition": 0.15, "formal_shell": 0.08},
    },
    "thesis": {
        "label": "学位论文",
        "specificity_target": 36.0,
        "sent_mean_low": 45.0,
        "sent_mean_high": 105.0,
        "period_high": 21.0,
        "period_low": 6.5,
        "weights": {"specificity_low": 0.24, "fragmented": 0.16, "over_smooth": 0.20, "generic": 0.15, "repetition": 0.17, "formal_shell": 0.08},
    },
    "application": {
        "label": "学术项目申请书",
        "specificity_target": 42.0,
        "sent_mean_low": 38.0,
        "sent_mean_high": 88.0,
        "period_high": 23.0,
        "period_low": 7.5,
        "weights": {"specificity_low": 0.30, "fragmented": 0.14, "over_smooth": 0.16, "generic": 0.18, "repetition": 0.14, "formal_shell": 0.08},
    },
    "report": {
        "label": "正式报告",
        "specificity_target": 32.0,
        "sent_mean_low": 34.0,
        "sent_mean_high": 82.0,
        "period_high": 25.0,
        "period_low": 8.0,
        "weights": {"specificity_low": 0.27, "fragmented": 0.18, "over_smooth": 0.17, "generic": 0.18, "repetition": 0.12, "formal_shell": 0.08},
    },
    "official": {
        "label": "公文或机构文本",
        "specificity_target": 24.0,
        "sent_mean_low": 30.0,
        "sent_mean_high": 76.0,
        "period_high": 27.0,
        "period_low": 8.0,
        "weights": {"specificity_low": 0.20, "fragmented": 0.20, "over_smooth": 0.17, "generic": 0.22, "repetition": 0.12, "formal_shell": 0.09},
    },
    "general": {
        "label": "通用正式文本",
        "specificity_target": 30.0,
        "sent_mean_low": 34.0,
        "sent_mean_high": 88.0,
        "period_high": 24.0,
        "period_low": 7.5,
        "weights": {"specificity_low": 0.24, "fragmented": 0.18, "over_smooth": 0.19, "generic": 0.18, "repetition": 0.13, "formal_shell": 0.08},
    },
}

APPLICATION_TEMPLATE_PATTERNS = [
    re.compile(r"请勿删除或改动下述提纲"),
    re.compile(r"建议\s*\d+\s*字以内"),
    re.compile(r"此部分为重点阐述内容"),
    re.compile(r"与本项目相关的研究工作积累.*为开展本项目研究"),
    re.compile(r"本科以来学业成绩.*发表论文或专利.*获得奖励"),
]

REFERENCE_HEADING_RE = re.compile(r"^(参考文献|References?)\s*[:：]?\s*$", re.I)
SECTION_RESTART_RE = re.compile(
    r"^\s*(?:"
    r"\d+(?:\.\d+)*[.．、]?\s*"
    r"|[（(]?[一二三四五六七八九十]+[）).．、]\s*"
    r")"
    r"(?:项目|研究|拟解决|总体|关键|年度|预期|工作|本科|申请|其他|可行性|创新)",
    re.I,
)
APPENDIX_RESTART_RE = re.compile(r"^\s*(附录|补充材料|致谢)\b", re.I)


def clamp(x: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, x))


def chinese_chars(text: str) -> str:
    return "".join(re.findall(r"[\u4e00-\u9fff]", text))


def read_docx(path: Path, include_tables: bool = True) -> str:
    """Extract visible DOCX paragraphs; include table cells in document order by default."""
    if not include_tables:
        try:
            from docx import Document
        except Exception as exc:
            raise SystemExit(f"python-docx is required for .docx input: {exc}")
        doc = Document(str(path))
        return "\n".join(p.text.strip() for p in doc.paragraphs if p.text.strip())

    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    try:
        with zipfile.ZipFile(path) as archive:
            root = ET.fromstring(archive.read("word/document.xml"))
    except Exception as exc:
        raise SystemExit(f"Could not read DOCX XML: {exc}")
    paragraphs = []
    for paragraph in root.findall(".//w:p", ns):
        text = "".join((node.text or "") for node in paragraph.findall(".//w:t", ns)).strip()
        if text:
            paragraphs.append(text)
    return "\n".join(paragraphs)


def read_text(path: Path, include_tables: bool = True) -> str:
    if path.suffix.lower() == ".docx":
        return read_docx(path, include_tables=include_tables)
    return path.read_text(encoding="utf-8", errors="ignore")


def detect_doc_type(name: str, text: str) -> str:
    sample = f"{name}\n{text[:6000]}".lower()
    if any(term in sample for term in ["项目申请书", "立项依据", "关键科学问题", "研究基础"]):
        return "application"
    if any(term in sample for term in ["学位论文", "博士论文", "硕士论文", "本章小结"]):
        return "thesis"
    if any(term in sample for term in ["情况报告", "调研报告", "评估报告", "分析报告"]):
        return "report"
    if any(term in sample for term in ["通知", "通报", "请示", "函", "实施意见"]):
        return "official"
    if any(term in sample for term in ["参考文献", "abstract", "关键词", "研究方法"]):
        return "academic-paper"
    return "general"


def is_template_line(line: str, doc_type: str) -> bool:
    if doc_type != "application":
        return False
    return any(pattern.search(line) for pattern in APPLICATION_TEMPLATE_PATTERNS)


def restarts_after_references(line: str) -> bool:
    """Recognize a real section after an embedded bibliography in structured documents."""
    return bool(SECTION_RESTART_RE.search(line) or APPENDIX_RESTART_RE.search(line))


def clean_body(text: str, doc_type: str = "general", strip_template: bool = True) -> str:
    lines = []
    in_refs = False
    for raw in text.splitlines():
        line = re.sub(r"\s+", " ", raw).strip()
        if not line:
            continue
        if REFERENCE_HEADING_RE.match(line):
            in_refs = True
            continue
        if in_refs:
            if restarts_after_references(line):
                in_refs = False
            else:
                continue
        if re.match(r"^(摘要|关键词|目录|姓名|学号|论文题目)[:：]?", line):
            continue
        if re.match(r"^[一二三四五六七八九十]+[、.．]\s*$", line):
            continue
        if strip_template and is_template_line(line, doc_type):
            continue
        if len(chinese_chars(line)) >= 4:
            lines.append(line)
    return "\n".join(lines)


def body_paragraphs(text: str, doc_type: str = "general", strip_template: bool = True) -> list[str]:
    return [
        p for p in clean_body(text, doc_type=doc_type, strip_template=strip_template).splitlines()
        if len(chinese_chars(p)) >= 20
    ]


def split_sentences(text: str) -> list[str]:
    chunks = re.split(r"(?<=[。！？!?；;])", re.sub(r"\s+", "", text))
    return [c for c in chunks if len(chinese_chars(c)) >= 6]


def ngrams(seq: str, n: int) -> Counter:
    return Counter(seq[i:i + n] for i in range(max(0, len(seq) - n + 1)))


def count_terms(text: str, terms: list[str]) -> int:
    return sum(text.count(term) for term in terms)


def _repeated_ratio(counter: Counter) -> float:
    if not counter:
        return 0.0
    return sum(c - 1 for c in counter.values() if c > 1) / max(sum(counter.values()), 1)


def base_features(
    text: str,
    doc_type: str = "general",
    strip_template: bool = True,
    whitelist: list[str] | None = None,
) -> dict[str, float]:
    body = clean_body(text, doc_type=doc_type, strip_template=strip_template)
    cn = chinese_chars(body)
    cn_len = max(len(cn), 1)
    sents = split_sentences(body)
    sent_lengths = [len(chinese_chars(s)) for s in sents] or [0]
    english_tokens = re.findall(r"[A-Za-z][A-Za-z0-9öÖüÜäÄéÉ\-]{1,}", body)
    paren_count = sum(body.count(ch) for ch in "()（）")
    period_count = body.count("。")
    comma_count = sum(body.count(ch) for ch in "，,")
    anchors = count_terms(body, ANCHOR_TERMS) + len(re.findall(r"\[[0-9,\-–—\s]+\]", body))
    academic = count_terms(body, ACADEMIC_MARKERS)
    generic = count_terms(body, GENERIC_FORMAL)
    review_shell = count_terms(body, REVIEW_SHELLS)
    mechanical = count_terms(body, MECHANICAL_PRECISION)
    number_tokens = re.findall(r"(?<![A-Za-z])\d+(?:\.\d+)?%?", body)
    citation_tokens = re.findall(r"\[[0-9,\-–—\s]+\]|[（(][^）)]*\d{4}[^）)]*[）)]", body)
    n4 = ngrams(cn, 4)
    n8 = ngrams(cn, 8)
    whitelist_cn = [chinese_chars(term) for term in (whitelist or []) if chinese_chars(term)]
    if whitelist_cn:
        n8 = Counter({gram: count for gram, count in n8.items() if not any(gram in term or term in gram for term in whitelist_cn)})
    normalized_sentences = [re.sub(r"[\W_]+", "", s) for s in sents]
    sentence_counts = Counter(s for s in normalized_sentences if len(chinese_chars(s)) >= 12)
    duplicate_sentence_ratio = _repeated_ratio(sentence_counts)
    repeated_4gram = _repeated_ratio(n4)
    repeated_8gram = _repeated_ratio(n8)
    sent_mean = statistics.mean(sent_lengths) if sent_lengths else 0.0
    sent_std = statistics.pstdev(sent_lengths) if len(sent_lengths) > 1 else 0.0
    sent_cv = sent_std / sent_mean if sent_mean else 0.0
    return {
        "body_cn": len(cn),
        "sentences": len(sents),
        "sent_mean": sent_mean,
        "sent_std": sent_std,
        "sent_cv": sent_cv,
        "period_k": period_count * 1000 / cn_len,
        "comma_k": comma_count * 1000 / cn_len,
        "paren_k": paren_count * 1000 / cn_len,
        "english_k": len(english_tokens) * 1000 / cn_len,
        "anchor_k": anchors * 1000 / cn_len,
        "number_k": len(number_tokens) * 1000 / cn_len,
        "citation_k": len(citation_tokens) * 1000 / cn_len,
        "academic_k": academic * 1000 / cn_len,
        "generic_k": generic * 1000 / cn_len,
        "review_shell_k": review_shell * 1000 / cn_len,
        "mechanical_precision_k": mechanical * 1000 / cn_len,
        "repeated_4gram": repeated_4gram,
        "repeated_8gram": repeated_8gram,
        "duplicate_sentence_ratio": duplicate_sentence_ratio,
    }


def paperpass_proxy(f: dict[str, float], doc_type: str) -> tuple[float, dict[str, float]]:
    """Return a document-profiled style-risk proxy; length is deliberately excluded."""
    profile = DOC_PROFILES[doc_type]
    specificity_marker = f["anchor_k"] + 0.55 * f["number_k"] + 1.5 * f["citation_k"]
    specificity_low = clamp((profile["specificity_target"] - specificity_marker) / profile["specificity_target"] * 100)
    fragmented = max(
        clamp((f["period_k"] - profile["period_high"]) / 10 * 100),
        clamp((profile["sent_mean_low"] - f["sent_mean"]) / max(profile["sent_mean_low"] * 0.55, 1) * 100),
        clamp((0.34 - f["sent_cv"]) / 0.18 * 100),
    )
    over_smooth = max(
        clamp((profile["period_low"] - f["period_k"]) / max(profile["period_low"] * 0.65, 1) * 100),
        clamp((f["sent_mean"] - profile["sent_mean_high"]) / 45 * 100),
    )
    generic_risk = clamp(
        max(0.0, f["academic_k"] - 34) / 10 * 35
        + max(0.0, profile["specificity_target"] - specificity_marker) / max(profile["specificity_target"], 1) * 55
        + f["generic_k"] / 3 * 20
    )
    repetition_risk = max(
        clamp((f["repeated_8gram"] - 0.018) / 0.055 * 100),
        clamp(f["duplicate_sentence_ratio"] / 0.08 * 100),
    )
    formal_shell_risk = clamp(
        f["mechanical_precision_k"] / 10 * 25
        + f["review_shell_k"] / 8 * 25
    )
    risks = {
        "specificity_marker": specificity_marker,
        "specificity_low": specificity_low,
        "fragmented": fragmented,
        "over_smooth": over_smooth,
        "generic": generic_risk,
        "repetition": repetition_risk,
        "formal_shell": formal_shell_risk,
    }
    weighted = sum(risks[key] * weight for key, weight in profile["weights"].items())
    score = 5.0 + 0.95 * weighted
    return clamp(score), risks


def score_unit(
    text: str,
    para_index: int | None = None,
    sent_index: int | None = None,
    doc_type: str = "general",
) -> dict[str, Any]:
    cn_len = max(len(chinese_chars(text)), 1)
    english_tokens = re.findall(r"[A-Za-z][A-Za-z0-9öÖüÜäÄéÉ\-]{1,}", text)
    paren_count = sum(text.count(ch) for ch in "()（）")
    theory_hits = count_terms(text, LOCAL_THEORY_TERMS)
    connective_hits = count_terms(text, LOCAL_CONNECTIVE_PATTERNS)
    mechanical_hits = count_terms(text, MECHANICAL_PRECISION)
    generic_hits = count_terms(text, GENERIC_FORMAL)
    anchor_hits = count_terms(text, ANCHOR_TERMS)
    effects = count_terms(text, ["腹语效应", "McGurk", "SIFI", "声音诱发闪光"])
    author_year_start = 1 if AUTHOR_YEAR_START_RE.search(text) else 0
    english_k = len(english_tokens) * 1000 / cn_len
    paren_k = paren_count * 1000 / cn_len
    english_cluster = max(0, len(english_tokens) - 2) if english_k > 35 else 0
    paren_cluster = max(0, paren_count - 2) if paren_k > 30 else 0
    local_score = clamp(
        english_cluster * 10
        + paren_cluster * 5
        + theory_hits * 12
        + connective_hits * 6
        + mechanical_hits * 7
        + generic_hits * 8
        + effects * 5
        + author_year_start * 18
        + clamp((cn_len - 180) / 80 * 20)
    )
    reasons = []
    if english_cluster > 0:
        reasons.append("局部英文/术语密度高")
    if paren_cluster > 0:
        reasons.append("括号解释集中")
    if theory_hits >= 2:
        reasons.append("抽象理论名或模型变量堆叠")
    if connective_hits >= 3:
        reasons.append("if-then/转承链明显")
    if mechanical_hits >= 2:
        reasons.append("机械综述壳集中")
    if generic_hits >= 1:
        reasons.append("泛化正式套话")
    if author_year_start:
        reasons.append("作者年份式段首")
    if effects >= 3:
        reasons.append("经典效应列表化")
    return {
        "paragraph_index": para_index,
        "sentence_index": sent_index,
        "score": local_score,
        "cn_len": cn_len,
        "english_k": english_k,
        "paren_k": paren_k,
        "anchor_hits": anchor_hits,
        "theory_hits": theory_hits,
        "connective_hits": connective_hits,
        "mechanical_hits": mechanical_hits,
        "generic_hits": generic_hits,
        "reasons": reasons,
        "text": text,
        "snippet": text[:140],
    }


def paragraph_report(text: str, doc_type: str, strip_template: bool, top: int = 5) -> list[dict[str, Any]]:
    rows = []
    for idx, para in enumerate(body_paragraphs(text, doc_type=doc_type, strip_template=strip_template), start=1):
        row = score_unit(para, para_index=idx, doc_type=doc_type)
        row["sentence_count"] = len(split_sentences(para))
        row["sent_mean"] = statistics.mean(
            [len(chinese_chars(s)) for s in split_sentences(para)]
        ) if split_sentences(para) else 0.0
        rows.append(row)
    return sorted(rows, key=lambda x: x["score"], reverse=True)[:top]


def sentence_report(text: str, doc_type: str, strip_template: bool, top: int = 8) -> list[dict[str, Any]]:
    rows = []
    for pidx, para in enumerate(body_paragraphs(text, doc_type=doc_type, strip_template=strip_template), start=1):
        for sidx, sent in enumerate(split_sentences(para), start=1):
            rows.append(score_unit(sent, para_index=pidx, sent_index=sidx, doc_type=doc_type))
    return sorted(rows, key=lambda x: x["score"], reverse=True)[:top]


def advice(risks: dict[str, float], features: dict[str, float] | None = None) -> list[str]:
    labels = sorted(
        [(v, k) for k, v in risks.items() if k != "specificity_marker"],
        reverse=True,
    )
    mapping = {
        "specificity_low": "增加真实且可核查的对象、样本、指标、阈值、材料或证据来源，不要用术语堆叠替代具体性。",
        "fragmented": "合并过短句，减少碎句和连续句号，让句群有展开。",
        "over_smooth": "拆分过长句，加入具体条件或反例，避免整段一滑到底。",
        "generic": "替换泛化学术词，写清对象、任务、指标、限制和证据来源。",
        "repetition": "检查重复长片段和整句复用；必要专业术语保持一致，不要为了降重替换规范术语。",
        "formal_shell": "减少机械综述壳，如反复的“意义在于/价值在于/提供框架”。",
    }
    short_passage = bool(features and features.get("body_cn", 0) < 800)
    few_sentences = bool(features and features.get("sentences", 0) < 3)
    tips = []
    for value, key in labels:
        if value < 12:
            continue
        if few_sentences and key == "fragmented":
            continue
        tips.append(mapping[key])
        if len(tips) >= 3:
            break
    return tips or ["未见突出的整体指标风险；优先查看局部段落和句子表。"]


def local_advice(items: list[dict[str, Any]]) -> list[str]:
    if not items:
        return []
    all_reasons = "；".join("、".join(x["reasons"]) for x in items)
    tips = []
    if "局部英文/术语密度高" in all_reasons or "抽象理论名或模型变量堆叠" in all_reasons:
        tips.append("把一段中的多个英文理论名拆散：保留首次术语，后文改用中文简称或具体任务/指标。")
    if "if-then/转承链明显" in all_reasons or "机械综述壳集中" in all_reasons:
        tips.append("减少“如果/则/因此/这样一来/可以被放入框架”连续链，改成材料顺序或对比句。")
    if "作者年份式段首" in all_reasons:
        tips.append("避免用“作者（年份）提出...”起段，改从实验问题、任务矛盾或模型缺口进入。")
    if "经典效应列表化" in all_reasons:
        tips.append("不要在同一句列完多个经典效应，拆成一个主例加一个补例，并说明条件差异。")
    if "泛化正式套话" in all_reasons:
        tips.append("把“重要意义/理论框架/价值在于”等判断改成具体对象、条件或证据。")
    return tips


def risk_level(score: float) -> str:
    if score < 20:
        return "low"
    if score < 40:
        return "moderate"
    if score < 60:
        return "elevated"
    return "high"


def length_assessment(body_cn: int, target_min: int | None, target_max: int | None) -> dict[str, Any]:
    status = "not-scored"
    if target_min is not None and body_cn < target_min:
        status = "below-target"
    elif target_max is not None and body_cn > target_max:
        status = "above-target"
    elif target_min is not None or target_max is not None:
        status = "within-target"
    return {"body_cn": body_cn, "target_min": target_min, "target_max": target_max, "status": status}


def analyze(
    name: str,
    text: str,
    top: int = 5,
    doc_type: str = "auto",
    strip_template: bool = True,
    whitelist: list[str] | None = None,
    target_min: int | None = None,
    target_max: int | None = None,
) -> dict[str, Any]:
    resolved_type = detect_doc_type(name, text) if doc_type == "auto" else doc_type
    features = base_features(text, doc_type=resolved_type, strip_template=strip_template, whitelist=whitelist)
    score, risks = paperpass_proxy(features, resolved_type)
    paragraphs = paragraph_report(text, doc_type=resolved_type, strip_template=strip_template, top=top)
    sentences = sentence_report(text, doc_type=resolved_type, strip_template=strip_template, top=max(top, 8))
    local_items = [p for p in paragraphs if p["score"] >= 35]
    return {
        "name": name,
        "document_type": resolved_type,
        "document_type_label": DOC_PROFILES[resolved_type]["label"],
        "score": score,
        "level": risk_level(score),
        "features": features,
        "risks": risks,
        "length_assessment": length_assessment(int(features["body_cn"]), target_min, target_max),
        "preprocessing": {
            "template_lines_excluded": strip_template and resolved_type == "application",
            "whitelist_terms": whitelist or [],
        },
        "advice": advice(risks, features),
        "local_red_flags": local_items,
        "local_advice": local_advice(local_items),
        "top_paragraphs": paragraphs,
        "top_sentences": sentences,
        "note": "Profile-adjusted PaperPass-like writing-control proxy; length is reported separately and the score is not a detector guarantee.",
    }


def iter_paths(target: Path) -> list[Path]:
    if target.is_dir():
        files = []
        for suffix in ("*.docx", "*.txt", "*.md"):
            files.extend(target.glob(suffix))
        return sorted(files)
    return [target]


def collect_inputs(args: argparse.Namespace) -> list[tuple[str, str]]:
    items: list[tuple[str, str]] = []
    if args.text:
        items.append(("provided-text", args.text))
    if args.stdin:
        items.append(("stdin", sys.stdin.read()))
    if args.target:
        target = Path(args.target)
        for path in iter_paths(target):
            if path.suffix.lower() in {".docx", ".txt", ".md"}:
                items.append((path.name, read_text(path, include_tables=not args.exclude_tables)))
    return items


def format_num(value: float) -> str:
    return f"{value:.2f}"


def console_print(result: dict[str, Any]) -> None:
    f = result["features"]
    print(f"\n{result['name']}")
    print(
        f"PaperPass-like proxy: {result['score']:.2f} ({result['level']}); "
        f"profile={result['document_type']} ({result['document_type_label']})"
    )
    if f["body_cn"] < 800:
        print("Short-passage warning: whole-document score is noisy; prioritize local paragraph and sentence diagnostics.")
    print(
        "Metrics: "
        f"body_cn={f['body_cn']}, sent_mean={f['sent_mean']:.2f}, cv={f['sent_cv']:.2f}, "
        f"period_k={f['period_k']:.2f}, english_k={f['english_k']:.2f}, "
        f"paren_k={f['paren_k']:.2f}, anchor_k={f['anchor_k']:.2f}"
    )
    print(
        "Risks: "
        + ", ".join(f"{k}={v:.1f}" for k, v in result["risks"].items() if k != "specificity_marker")
    )
    length = result["length_assessment"]
    if length["status"] != "not-scored":
        print(
            f"Length: {length['status']} (body_cn={length['body_cn']}, "
            f"target_min={length['target_min']}, target_max={length['target_max']}); not included in risk score"
        )
    for tip in result["advice"]:
        print(f"- {tip}")
    if result["local_red_flags"]:
        print("Local red-flag paragraphs:")
        for item in result["local_red_flags"]:
            reasons = "、".join(item["reasons"]) or "局部聚集风险"
            print(
                f"  #{item['paragraph_index']} local={item['score']:.1f} "
                f"english_k={item['english_k']:.1f} paren_k={item['paren_k']:.1f}: {reasons}"
            )
            print(f"    {item['snippet']}")
        for tip in result["local_advice"]:
            print(f"- {tip}")


def markdown_report(results: list[dict[str, Any]]) -> str:
    lines = ["# AIGC Formal Writing Detection Report", ""]
    for result in results:
        f = result["features"]
        lines.extend([
            f"## {result['name']}",
            "",
            f"- PaperPass-like proxy: **{result['score']:.2f}** ({result['level']})",
            f"- Document profile: **{result['document_type']}** ({result['document_type_label']})",
            f"- Note: {result['note']}",
            *(
                ["- Short-passage warning: whole-document score is noisy; prioritize local paragraph and sentence diagnostics."]
                if f["body_cn"] < 800
                else []
            ),
            "",
            "### Overall Metrics",
            "",
            "| Metric | Value |",
            "| --- | ---: |",
            f"| Chinese body chars | {f['body_cn']} |",
            f"| Sentences | {f['sentences']} |",
            f"| Sentence mean | {format_num(f['sent_mean'])} |",
            f"| Sentence std | {format_num(f['sent_std'])} |",
            f"| Sentence CV | {format_num(f['sent_cv'])} |",
            f"| Periods / 1000 Chinese chars | {format_num(f['period_k'])} |",
            f"| Commas / 1000 Chinese chars | {format_num(f['comma_k'])} |",
            f"| English tokens / 1000 Chinese chars | {format_num(f['english_k'])} |",
            f"| Parentheses / 1000 Chinese chars | {format_num(f['paren_k'])} |",
            f"| Anchor terms / 1000 Chinese chars | {format_num(f['anchor_k'])} |",
            f"| Numbers / 1000 Chinese chars | {format_num(f['number_k'])} |",
            f"| Citations / 1000 Chinese chars | {format_num(f['citation_k'])} |",
            f"| Academic markers / 1000 Chinese chars | {format_num(f['academic_k'])} |",
            f"| Generic formal markers / 1000 Chinese chars | {format_num(f['generic_k'])} |",
            f"| Mechanical precision markers / 1000 Chinese chars | {format_num(f['mechanical_precision_k'])} |",
            f"| Repeated 4-gram ratio | {format_num(f['repeated_4gram'])} |",
            f"| Repeated 8-gram ratio | {format_num(f['repeated_8gram'])} |",
            f"| Duplicate sentence ratio | {format_num(f['duplicate_sentence_ratio'])} |",
            "",
            "### Risk Components",
            "",
            "| Component | Value |",
            "| --- | ---: |",
        ])
        for key, value in result["risks"].items():
            lines.append(f"| {key} | {format_num(value)} |")
        length = result["length_assessment"]
        lines.extend([
            "",
            "### Length Compliance (not included in risk score)",
            "",
            f"- Status: {length['status']}",
            f"- Body Chinese characters: {length['body_cn']}",
            f"- Target minimum: {length['target_min']}",
            f"- Target maximum: {length['target_max']}",
        ])
        lines.extend(["", "### Recommendations", ""])
        for tip in result["advice"]:
            lines.append(f"- {tip}")
        for tip in result["local_advice"]:
            lines.append(f"- {tip}")
        lines.extend(["", "### Top Local Red-Flag Paragraphs", ""])
        if result["top_paragraphs"]:
            lines.extend([
                "| # | Local score | CN len | Sent mean | English/k | Paren/k | Reasons | Snippet |",
                "| ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |",
            ])
            for item in result["top_paragraphs"]:
                reasons = "、".join(item["reasons"]) or "无明显局部红旗"
                snippet = str(item["snippet"]).replace("|", "\\|")
                lines.append(
                    f"| {item['paragraph_index']} | {format_num(item['score'])} | {item['cn_len']} | "
                    f"{format_num(item.get('sent_mean', 0.0))} | {format_num(item['english_k'])} | "
                    f"{format_num(item['paren_k'])} | {reasons} | {snippet} |"
                )
        else:
            lines.append("No paragraphs detected.")
        lines.extend(["", "### Top Sentence-Level Risk Candidates", ""])
        if result["top_sentences"]:
            lines.extend([
                "| Para | Sent | Local score | CN len | English/k | Reasons | Snippet |",
                "| ---: | ---: | ---: | ---: | ---: | --- | --- |",
            ])
            for item in result["top_sentences"]:
                reasons = "、".join(item["reasons"]) or "无明显局部红旗"
                snippet = str(item["snippet"]).replace("|", "\\|")
                lines.append(
                    f"| {item['paragraph_index']} | {item['sentence_index']} | {format_num(item['score'])} | "
                    f"{item['cn_len']} | {format_num(item['english_k'])} | {reasons} | {snippet} |"
                )
        else:
            lines.append("No sentences detected.")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Score Chinese formal writing against PaperPass-like AIGC style risk."
    )
    parser.add_argument("target", nargs="?", help="A .docx/.txt/.md file, a folder, or omit when using --text/--stdin.")
    parser.add_argument("--text", help="Direct text passage to analyze.")
    parser.add_argument("--stdin", action="store_true", help="Read text from stdin.")
    parser.add_argument(
        "--doc-type",
        choices=["auto", *DOC_PROFILES.keys()],
        default="auto",
        help="Select a document profile; auto detects from the filename and content.",
    )
    parser.add_argument("--target-min", type=int, help="Optional minimum Chinese-character target; reported separately.")
    parser.add_argument("--target-max", type=int, help="Optional maximum Chinese-character target; reported separately.")
    parser.add_argument(
        "--include-template",
        action="store_true",
        help="Include recognized application-form instructions and fixed template lines in scoring.",
    )
    parser.add_argument(
        "--exclude-tables",
        action="store_true",
        help="For DOCX, score ordinary document paragraphs only; table text is included by default.",
    )
    parser.add_argument(
        "--term-whitelist",
        action="append",
        default=[],
        help="Necessary domain term to exempt from long-phrase repetition analysis; repeat the option as needed.",
    )
    parser.add_argument("--report", help="Write a detailed Markdown report to this path.")
    parser.add_argument("--json-out", help="Write machine-readable JSON to this path.")
    parser.add_argument("--top", type=int, default=5, help="Number of top paragraphs/sentences to include.")
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = parse_args(argv[1:])
    items = collect_inputs(args)
    if not items:
        print("No input. Provide a file/folder, --text, or --stdin.", file=sys.stderr)
        return 2
    if args.target_min is not None and args.target_max is not None and args.target_min > args.target_max:
        print("--target-min cannot exceed --target-max.", file=sys.stderr)
        return 2
    results = [
        analyze(
            name,
            text,
            top=args.top,
            doc_type=args.doc_type,
            strip_template=not args.include_template,
            whitelist=args.term_whitelist,
            target_min=args.target_min,
            target_max=args.target_max,
        )
        for name, text in items
    ]
    for result in results:
        console_print(result)
    if args.report:
        report_path = Path(args.report)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(markdown_report(results), encoding="utf-8")
        print(f"\nWrote Markdown report: {report_path}")
    if args.json_out:
        json_path = Path(args.json_out)
        json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Wrote JSON report: {json_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
