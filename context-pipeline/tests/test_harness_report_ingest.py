from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from app.ingest.harness_reports import ingest_harness_reports
from app.storage.repository import AssetRepository


class HarnessReportIngestTest(unittest.TestCase):
    def test_ingests_suite_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            reports = root / "reports"
            reports.mkdir()
            (reports / "suite.json").write_text(
                json.dumps(
                    {
                        "results": [
                            {
                                "case": "case_003",
                                "mode": "grep_agent",
                                "patch_generated": True,
                                "guard_reason": "patch applied",
                                "tests_ok": False,
                                "context": [
                                    {"file_path": "profile.py", "symbol_name": "get_display_name"}
                                ],
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            config = root / "sources.yaml"
            config.write_text(
                """
project_id: news-opinion-analysis
kb_id: lab-private-kb
sources:
  - source_id: harness_reports
    source_type: harness_report
    path: reports
    include: ["**/*.json"]
""",
                encoding="utf-8",
            )
            repo = AssetRepository(root / "assets.sqlite3")
            summary = ingest_harness_reports(config, repo)
            assets = repo.list_assets(project_id="news-opinion-analysis", asset_types=["harness_report"])
            self.assertEqual(summary["seen"], 1)
            self.assertEqual(len(assets), 1)
            self.assertIn("get_display_name", assets[0].related_symbols)


if __name__ == "__main__":
    unittest.main()

