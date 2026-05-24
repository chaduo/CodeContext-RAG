import ast
from pathlib import Path

def check_syntax(code: str) -> tuple[bool, str]:
    """Check whether Python code can be parsed by ast.parse."""
    try:
        ast.parse(code)
        compile(code, "<string>", "exec")
        return True, "syntax ok"
    except SyntaxError as error:
        return False, f"syntax error: {error.msg} at line {error.lineno}"
def extract_symbols(code: str) -> dict[str, set[str]]:
    """Extract top-level function and class names from Python code."""
    #note:拆解代码结构，提取代码中的函数和类的名称
    tree = ast.parse(code)

    functions = set()
    classes = set()

    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            functions.add(node.name)
        elif isinstance(node, ast.AsyncFunctionDef):
            functions.add(node.name)
        elif isinstance(node, ast.ClassDef):
            classes.add(node.name)

    return {
        "functions": functions,
        "classes": classes,
    }
def check_structure_preserved(original_code: str, new_code: str) -> tuple[bool, str]:
    """Check that top-level functions/classes from original code still exist."""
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
def check_edit(
    original_code: str,
    new_code: str,
    file_path=None,
    expected_mtime=None,
) -> tuple[bool, str]:
    """Run all edit safety checks."""
    if file_path is not None and expected_mtime is not None:
        mtime_ok, mtime_reason = check_mtime(file_path, expected_mtime)
        if not mtime_ok:
            return False, mtime_reason

    syntax_ok, syntax_reason = check_syntax(new_code)
    if not syntax_ok:
        return False, syntax_reason

    structure_ok, structure_reason = check_structure_preserved(original_code, new_code)
    if not structure_ok:
        return False, structure_reason

    return True, "edit accepted"

    return True, "edit accepted"
def get_file_mtime(path: str) -> float:
    """Return file modified time."""
    return Path(path).stat().st_mtime


def check_mtime(path: str, expected_mtime: float) -> tuple[bool, str]:
    """Check whether file was modified after it was read."""
    current_mtime = get_file_mtime(path)

    if current_mtime != expected_mtime:
        return False, "file changed since last read"

    return True, "mtime ok"