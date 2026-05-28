from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.graph.codegraph import (
    get_experiment_logs_for_module,
    search_historical_decisions,
    trace_code_decision,
)
from app.models.asset import KnowledgeAsset
from app.models.relation import Relation
from app.models.retrieve import RetrieveRequest
from app.retrieval.context_builder import build_context
from app.retrieval.hybrid_retriever import retrieve_assets
from app.storage.repository import AssetRepository


class HybridGraphRetrievalTest(unittest.TestCase):
    def test_hybrid_retrieval_expands_from_symbol_to_hidden_experience(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "assets.sqlite3"
            repo = AssetRepository(db_path)
            repo.upsert_asset(
                KnowledgeAsset(
                    asset_id="symbol_build_sentiment_input",
                    project_id="news-opinion-analysis",
                    kb_id="lab-private-kb",
                    asset_type="code_symbol",
                    title="sentiment_pipeline.py::build_sentiment_input",
                    content="def build_sentiment_input(news_item): ...",
                    source_path="sentiment_pipeline.py",
                    source_type="project_repo",
                    doc_version="v1",
                    content_hash="h1",
                    file_path="sentiment_pipeline.py",
                    symbol_name="build_sentiment_input",
                    symbol_type="function",
                )
            )
            repo.upsert_asset(
                KnowledgeAsset(
                    asset_id="issue_hidden_decision",
                    project_id="news-opinion-analysis",
                    kb_id="lab-private-kb",
                    asset_type="issue",
                    title="Historical decision",
                    content="Do not drop empty title samples.",
                    source_path="issues/empty_title.md",
                    source_type="local_docs",
                    doc_version="v1",
                    content_hash="h2",
                    related_symbols=["build_sentiment_input"],
                )
            )
            repo.upsert_asset(
                KnowledgeAsset(
                    asset_id="experiment_body_preview",
                    project_id="news-opinion-analysis",
                    kb_id="lab-private-kb",
                    asset_type="experiment",
                    title="Body preview fallback",
                    content="Best fallback is body preview for sentiment input.",
                    source_path="experiments/body_preview.md",
                    source_type="local_docs",
                    doc_version="v1",
                    content_hash="h3",
                    related_files=["sentiment_pipeline.py"],
                )
            )
            repo.insert_relation(
                Relation(
                    "issue_hidden_decision",
                    "mentions",
                    "symbol_build_sentiment_input",
                    "test",
                )
            )

            response = retrieve_assets(
                RetrieveRequest(
                    query="why change build_sentiment_input",
                    project_id="news-opinion-analysis",
                    top_k=5,
                ),
                db_path,
            )

            titles = [item.title for item in response.results]
            self.assertIn("sentiment_pipeline.py::build_sentiment_input", titles)
            self.assertIn("Historical decision", titles)
            issue = next(item for item in response.results if item.title == "Historical decision")
            self.assertIn("graph", issue.metadata["retrieval"]["channels"])

            trace = trace_code_decision(
                "build_sentiment_input",
                project_id="news-opinion-analysis",
                repo=repo,
            )
            self.assertEqual(trace["related_issues"][0]["title"], "Historical decision")

            decisions = search_historical_decisions(
                "build_sentiment_input",
                project_id="news-opinion-analysis",
                repo=repo,
            )
            self.assertEqual(decisions["decisions"][0]["title"], "Historical decision")

            experiments = get_experiment_logs_for_module(
                "sentiment_pipeline.py",
                project_id="news-opinion-analysis",
                repo=repo,
            )
            self.assertEqual(experiments["experiments"][0]["title"], "Body preview fallback")

            context = build_context(
                {
                    "task": "fix build_sentiment_input using historical decision",
                    "project_id": "news-opinion-analysis",
                    "budget_tokens": 1000,
                },
                db_path,
            )
            self.assertTrue(context["graph_context"])
            self.assertEqual(context["graph_context"][0]["target"], "build_sentiment_input")


if __name__ == "__main__":
    unittest.main()
