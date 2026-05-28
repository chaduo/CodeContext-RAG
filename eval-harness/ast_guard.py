from __future__ import annotations

import ast
from pathlib import Path


def check_syntax(code: str) -> tuple[bool, str]:
    try:
        ast.parse(code)
        compile(code, "<string>", "exec")
        return True, "syntax ok"
    except SyntaxError as error:
        return False, f"syntax error: {error.msg} at line {error.lineno}"


def extract_symbols(code: str) -> dict[str, set[str]]:
    tree = ast.parse(code)
    functions = set()
    classes = set()

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions.add(node.name)
        elif isinstance(node, ast.ClassDef):
            classes.add(node.name)

    return {"functions": functions, "classes": classes}


def check_structure_preserved(original_code: str, new_code: str) -> tuple[bool, str]:
    original_symbols = extract_symbols(original_code)
    new_symbols = extract_symbols(new_code)

    missing_functions = original_symbols["functions"] - new_symbols["functions"]
    missing_classes = original_symbols["classes"] - new_symbols["classes"]

    if missing_functions or missing_classes:
        parts = []
        if missing_functions:
            parts.append(f"missing functions: {sorted(missing_functions)}")
        if missing_classes:
            parts.append(f"missing classes: {sorted(missing_classes)}")
        return False, "; ".join(parts)

    return True, "structure preserved"


def check_edit(original_code: str, new_code: str, file_path: Path | None = None) -> tuple[bool, str]:
    syntax_ok, syntax_reason = check_syntax(new_code)
    if not syntax_ok:
        return False, syntax_reason

    structure_ok, structure_reason = check_structure_preserved(original_code, new_code)
    if not structure_ok:
        return False, structure_reason

    return True, "edit accepted"

