from __future__ import annotations

import unittest

from app.retrieval.evidence_gate import evaluate_evidence_gate, verify_claims
from app.retrieval.query_planner import build_query_plan


class EvidenceGateTest(unittest.TestCase):
    def test_claim_support_rejects_contradicted_drop_claim(self):
        evidence = [
            {
                "asset_id": "issue1",
                "asset_type": "issue",
                "title": "History Issue",
                "content": "Decision: Do not drop empty-title samples. The fix should happen in the sentiment input builder, not in the dataset loader.",
                "metadata": {"related_symbols": ["build_sentiment_input"], "related_files": ["sentiment_pipeline.py"]},
            }
        ]
        claims = [
            "Empty-title samples should not be dropped.",
            "The system should drop empty-title samples before sentiment inference.",
        ]
        rows = verify_claims(claims, evidence)
        self.assertTrue(rows[0].supported)
        self.assertFalse(rows[1].supported)

    def test_evidence_gate_checks_required_code_and_history(self):
        plan = build_query_plan("fix empty title sentiment fallback")
        context = {
            "related_issues": [
                {
                    "asset_id": "issue1",
                    "asset_type": "issue",
                    "title": "History Issue",
                    "content": "Do not drop empty-title samples. Fix sentiment input builder.",
                    "metadata": {"related_symbols": ["build_sentiment_input"], "related_files": ["sentiment_pipeline.py"]},
                }
            ],
            "related_symbols": [
                {
                    "asset_id": "symbol1",
                    "asset_type": "code_symbol",
                    "title": "sentiment_pipeline.py::build_sentiment_input",
                    "content": "def build_sentiment_input(news_item): return news_item.get('title', '').strip()",
                    "source_path": "sentiment_pipeline.py",
                    "metadata": {"symbol_name": "build_sentiment_input", "file_path": "sentiment_pipeline.py"},
                }
            ],
        }
        gate = evaluate_evidence_gate(plan, context)
        self.assertTrue(gate.evidence_sufficient)
        self.assertEqual(gate.symbol_recall, 1.0)
        self.assertEqual(gate.file_recall, 1.0)


if __name__ == "__main__":
    unittest.main()
