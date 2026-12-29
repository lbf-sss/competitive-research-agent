"""Regression checks that run without connecting to DeepSeek."""
import unittest

from checks import CHECKS, INTERVENTIONS
from run_research import (
    ROOT, effective_ceiling, extract_claims, fact_tasks, make_retriever, read_evidence, render, validate,
)


class EvidenceChecks(unittest.TestCase):
    def setUp(self):
        self.sources = read_evidence(ROOT / "evidence.tsv")
        retriever = make_retriever(self.sources)
        self.evidence = {check.id: retriever(check.question).search() for check in CHECKS}
        claims = {}
        for check in CHECKS:
            rows = self.evidence[check.id]
            status = effective_ceiling(check, rows)
            row = rows[0]
            citations = [] if status == "unknown" else [
                {"id": row["id"], "excerpt": " ".join(row["body"].split()[:5])}
            ]
            claims[check.id] = {"status": status, "text": "测试文本。", "citations": citations}
        self.payload = {
            "claims": claims,
            "decision": {"priority": "grounded_revision", "options": {
                option: {"hypothesis": "试点假设。", "switch_if": "可观察的验证信号。",
                         "claims": ["shop.policy", "shop.precheck"]}
                for option in INTERVENTIONS
            }},
        }

    def test_accepts_complete_scoped_evidence(self):
        validate(self.payload, self.evidence)
        self.assertTrue(all(1 <= len(rows) <= 2 for rows in self.evidence.values()))
        self.assertIn("所有随机分组商家数", render(self.payload, self.sources))

    def test_two_distinct_sentences_from_one_document_are_valid(self):
        task = fact_tasks(self.evidence)["symphony.delivery"]
        ids = list(task["sentences"])[:2]
        raw = {"symphony.delivery": {"text": "下载或同步到 Ads Manager。", "evidence_ids": ids}}
        result = extract_claims(raw, {"symphony.delivery": task})
        self.payload["claims"].update(result)
        validate(self.payload, self.evidence)

    def test_extraction_rejects_unseen_sentence_id(self):
        task = fact_tasks(self.evidence)["symphony.delivery"]
        raw = {"symphony.delivery": {"text": "需核验。", "evidence_ids": ["S09.99"]}}
        with self.assertRaisesRegex(ValueError, "outside this question"):
            extract_claims(raw, {"symphony.delivery": task})

    def test_rejects_wrong_product_source(self):
        citation = self.payload["claims"]["capcut.input"]["citations"][0]
        citation["id"] = "S01"
        with self.assertRaisesRegex(ValueError, "out-of-scope"):
            validate(self.payload, self.evidence)

    def test_rejects_fabricated_excerpt(self):
        self.payload["claims"]["pippit.input"]["citations"][0]["excerpt"] = "Made up phrase about exports"
        with self.assertRaisesRegex(ValueError, "excerpt must match"):
            validate(self.payload, self.evidence)

    def test_rejects_launch_capability_as_current(self):
        self.payload["claims"]["symphony.url"]["status"] = "documented"
        with self.assertRaisesRegex(ValueError, "above evidence ceiling limited"):
            validate(self.payload, self.evidence)

    def test_missing_launch_source_forces_unknown(self):
        del self.sources["S10"]
        self.evidence["symphony.url"] = [self.sources["S09"]]
        with self.assertRaisesRegex(ValueError, "above evidence ceiling unknown"):
            validate(self.payload, self.evidence)
        self.payload["claims"]["symphony.url"] = {"status": "unknown", "text": "需实测。", "citations": []}
        validate(self.payload, self.evidence)
        self.assertNotIn("发布博客曾描述 URL 入口", render(self.payload, self.sources))

    def test_precheck_context_cannot_be_promoted_to_organic_publishing(self):
        self.payload["claims"]["symphony.organic"]["status"] = "documented"
        with self.assertRaisesRegex(ValueError, "above evidence ceiling unknown"):
            validate(self.payload, self.evidence)

    def test_decision_cannot_rely_on_unknown_claim(self):
        self.payload["decision"]["options"]["draft_speed"]["claims"] = ["symphony.organic"]
        with self.assertRaisesRegex(ValueError, "only supported claim"):
            validate(self.payload, self.evidence)


if __name__ == "__main__":
    unittest.main()
