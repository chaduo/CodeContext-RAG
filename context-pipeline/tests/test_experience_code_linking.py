from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.graph.relations import link_experience_assets
from app.models.asset import KnowledgeAsset
from app.retrieval.context_builder import build_context
from app.storage.repository import AssetRepository


class ExperienceCodeLinkingTest(unittest.TestCase):
    def test_links_experience_note_to_code_symbol_metadata_and_context(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "assets.sqlite3"
            repo = AssetRepository(db_path)
            repo.upsert_asset(
                KnowledgeAsset(
                    asset_id="issue_empty_title",
                    project_id="news-opinion-analysis",
                    kb_id="lab-private-kb",
                    asset_type="issue",
                    title="Empty title policy",
                    content=(
                        "Empty title samples must be kept. "
                        "The fix belongs in the sentiment input builder."
                    ),
                    source_path="issues/empty_title.md",
                    source_type="local_docs",
                    doc_version="v1",
                    content_hash="h1",
                )
            )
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
                    content_hash="h2",
                    file_path="sentiment_pipeline.py",
                    symbol_name="build_sentiment_input",
                    symbol_type="function",
                )
            )

            summary = link_experience_assets(repo, project_id="news-opinion-analysis")

            self.assertEqual(summary["linked_assets"], 1)
            issue = repo.list_assets(
                project_id="news-opinion-analysis",
                asset_types=["issue"],
            )[0]
            self.assertIn("build_sentiment_input", issue.related_symbols)
            self.assertIn("sentiment_pipeline.py", issue.related_files)
            self.assertEqual(
                issue.extra["linked_code_assets"][0]["asset_id"],
                "symbol_build_sentiment_input",
            )
            with repo.connection() as conn:
                relation = conn.execute(
                    """
                    SELECT relation_type FROM relations
                    WHERE src_asset_id = ? AND dst_asset_id = ?
                    """,
                    ("issue_empty_title", "symbol_build_sentiment_input"),
                ).fetchone()
            self.assertEqual(relation["relation_type"], "mentions")

            context = build_context(
                {"task": "empty title policy", "budget_tokens": 1000},
                db_path,
            )
            titles = [item["title"] for item in context["related_symbols"]]
            self.assertIn("sentiment_pipeline.py::build_sentiment_input", titles)


if __name__ == "__main__":
    unittest.main()
