from __future__ import annotations

import ast
from dataclasses import dataclass, field


@dataclass
class SymbolChunk:
    symbol_name: str
    symbol_type: str
    start_line: int
    end_line: int
    content: str
    calls: list[str] = field(default_factory=list)
    imports: list[str] = field(default_factory=list)


def parse_python_symbols(file_path: str, code: str) -> list[SymbolChunk]:
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return []

    lines = code.splitlines()
    module_imports = _collect_imports(tree)
    chunks: list[SymbolChunk] = []

    def add_node(node: ast.AST, name: str, symbol_type: str) -> None:
        start_line = getattr(node, "lineno", 1)
        end_line = getattr(node, "end_lineno", start_line)
        content = "\n".join(lines[start_line - 1:end_line])
        chunks.append(
            SymbolChunk(
                symbol_name=name,
                symbol_type=symbol_type,
                start_line=start_line,
                end_line=end_line,
                content=content,
                calls=sorted(_collect_calls(node)),
                imports=module_imports,
            )
        )

    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            add_node(node, node.name, "class")
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    add_node(child, f"{node.name}.{child.name}", "method")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            add_node(node, node.name, "function")

    return chunks


def _collect_calls(node: ast.AST) -> set[str]:
    calls = set()
    for child in ast.walk(node):
        if not isinstance(child, ast.Call):
            continue
        func = child.func
        if isinstance(func, ast.Name):
            calls.add(func.id)
        elif isinstance(func, ast.Attribute):
            calls.add(func.attr)
    return calls


def _collect_imports(tree: ast.AST) -> list[str]:
    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            imports.extend(f"{module}.{alias.name}".strip(".") for alias in node.names)
    return sorted(set(imports))
