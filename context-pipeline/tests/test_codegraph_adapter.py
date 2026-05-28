from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

from app.graph.codegraph_adapter import CodeGraphAdapter


class CodeGraphAdapterTest(unittest.TestCase):
    def test_query_parses_json_from_cli_stdout(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_cli = root / "fake_codegraph.py"
            fake_cli.write_text(
                "\n".join(
                    [
                        "import json, sys",
                        "args = sys.argv[1:]",
                        "if args and args[0] == 'query':",
                        "    print('prefix line')",
                        "    print(json.dumps({'kind': 'query', 'search': args[1], 'nodes': [{'name': 'build_sentiment_input'}]}))",
                        "elif args and args[0] == 'callers':",
                        "    print(json.dumps({'kind': 'callers', 'symbol': args[1], 'nodes': []}))",
                        "elif args and args[0] == 'callees':",
                        "    print(json.dumps({'kind': 'callees', 'symbol': args[1], 'nodes': []}))",
                        "elif args and args[0] == 'impact':",
                        "    print(json.dumps({'kind': 'impact', 'symbol': args[1], 'nodes': []}))",
                        "else:",
                        "    print('ok')",
                    ]
                ),
                encoding="utf-8",
            )
            adapter = CodeGraphAdapter(
                repo_root=root,
                command=[sys.executable, str(fake_cli)],
            )

            result = adapter.query("build_sentiment_input")
            self.assertTrue(result.ok)
            self.assertEqual(result.data["nodes"][0]["name"], "build_sentiment_input")

            trace = adapter.trace("build_sentiment_input")
            self.assertTrue(trace["ok"])
            self.assertEqual(trace["query"]["data"]["kind"], "query")
            self.assertEqual(trace["callers"]["data"]["kind"], "callers")

    def test_missing_cli_returns_unavailable_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            adapter = CodeGraphAdapter(
                repo_root=Path(tmp),
                command=["definitely-missing-codegraph-cli-for-test"],
            )
            result = adapter.query("anything")
            self.assertFalse(result.ok)
            self.assertFalse(result.available)
            self.assertIn("not installed", result.error)


if __name__ == "__main__":
    unittest.main()
