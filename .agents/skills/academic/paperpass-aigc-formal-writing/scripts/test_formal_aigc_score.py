import importlib.util
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).with_name("formal_aigc_score.py")
SPEC = importlib.util.spec_from_file_location("formal_aigc_score", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


class FormalAigcScoreTests(unittest.TestCase):
    def test_length_target_does_not_change_style_score(self):
        text = "本研究使用三个样本开展分析，并以准确率和置信区间作为评价指标。" * 30
        plain = MODULE.analyze("paper.txt", text, doc_type="academic-paper")
        limited = MODULE.analyze("paper.txt", text, doc_type="academic-paper", target_max=100)
        self.assertAlmostEqual(plain["score"], limited["score"])
        self.assertEqual(limited["length_assessment"]["status"], "above-target")

    def test_application_profile_and_template_exclusion(self):
        text = "\n".join([
            "请勿删除或改动下述提纲标题及括号中的文字（建议8000字以内）。",
            "项目申请书",
            "本项目采用四个样本开展测序，并依据覆盖度阈值筛选候选事件。",
        ])
        result = MODULE.analyze("项目申请书.docx", text, doc_type="auto")
        self.assertEqual(result["document_type"], "application")
        cleaned = MODULE.clean_body(text, doc_type="application", strip_template=True)
        self.assertNotIn("请勿删除", cleaned)

    def test_whitelist_does_not_increase_repetition_risk(self):
        text = "细胞类型特异性转录本结构用于候选筛选。" * 20
        base = MODULE.analyze("proposal.txt", text, doc_type="application")
        protected = MODULE.analyze(
            "proposal.txt", text, doc_type="application", whitelist=["细胞类型特异性转录本结构"]
        )
        self.assertLessEqual(protected["risks"]["repetition"], base["risks"]["repetition"])

    def test_embedded_references_resume_at_next_section(self):
        text = "\n".join([
            "1. 立项依据",
            "第一部分正文包含具体研究对象和分析指标。",
            "参考文献",
            "[1] Example A, et al. Journal, 2024.",
            "[2] Example B, et al. Journal, 2025.",
            "2. 项目的研究内容、研究目标，以及拟解决的关键科学问题",
            "第二部分正文包含样本数量、技术路线和评价标准。",
        ])
        cleaned = MODULE.clean_body(text, doc_type="application", strip_template=False)
        self.assertNotIn("Example A", cleaned)
        self.assertIn("第二部分正文", cleaned)


if __name__ == "__main__":
    unittest.main()
