from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.models.asset import KnowledgeAsset
from app.retrieval.context_builder import build_context
from app.retrieval.hybrid_retriever import retrieve_assets_dict
from app.storage.repository import AssetRepository


class ContextApiTest(unittest.TestCase):
    def test_retrieve_and_context_group_assets(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "assets.sqlite3"
            repo = AssetRepository(db_path)
            repo.upsert_asset(
                KnowledgeAsset(
                    asset_id="issue_1",
                    project_id="news-opinion-analysis",
                    kb_id="lab-private-kb",
                    asset_type="issue",
                    title="Empty title issue",
                    content="Do not drop empty-title samples. Use sentiment input builder.",
                    source_path="issues/empty.md",
                    source_type="local_docs",
                    doc_version="v1",
                    content_hash="h1",
                    related_symbols=["build_sentiment_input"],
                )
            )
            repo.upsert_asset(
                KnowledgeAsset(
                    asset_id="symbol_1",
                    project_id="news-opinion-analysis",
                    kb_id="lab-private-kb",
                    asset_type="code_symbol",
                    title="sentiment_pipeline.py::build_sentiment_input",
                    content="def build_sentiment_input(news_item): ...",
                    source_path="sentiment_pipeline.py",
                    source_type="project_repo",
                    doc_version="v1",
                    content_hash="h2",
                    symbol_name="build_sentiment_input",
                    related_tests=["tests/test_sentiment_pipeline.py"],
                )
            )
            retrieved = retrieve_assets_dict(
                {"query": "empty title sentiment input builder", "top_k": 5},
                db_path,
            )
            self.assertGreaterEqual(len(retrieved["results"]), 1)
            context = build_context(
                {"task": "fix empty title sentiment input builder", "budget_tokens": 1000},
                db_path,
            )
            self.assertTrue(context["related_issues"])
            self.assertTrue(context["related_symbols"])
            self.assertIn("tests/test_sentiment_pipeline.py", context["related_tests"])


if __name__ == "__main__":
    unittest.main()

