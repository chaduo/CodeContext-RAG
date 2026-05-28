from __future__ import annotations

import unittest

from app.parsing.ast_symbol_parser import parse_python_symbols


class AstSymbolParserTest(unittest.TestCase):
    def test_extracts_functions_classes_methods_calls_and_imports(self):
        code = """
import os
from pathlib import Path

def helper():
    return Path("x")

class Worker:
    def run(self):
        return helper()
"""
        symbols = parse_python_symbols("sample.py", code)
        names = {symbol.symbol_name for symbol in symbols}
        self.assertIn("helper", names)
        self.assertIn("Worker", names)
        self.assertIn("Worker.run", names)
        run = next(symbol for symbol in symbols if symbol.symbol_name == "Worker.run")
        self.assertIn("helper", run.calls)
        self.assertIn("os", run.imports)
        self.assertIn("pathlib.Path", run.imports)


if __name__ == "__main__":
    unittest.main()

