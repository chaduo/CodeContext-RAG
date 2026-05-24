import ast
from dataclasses import dataclass


@dataclass
class CodeChunk:
    file_path: str
    symbol_name: str
    symbol_type: str
    start_line: int
    end_line: int
    content: str

    def to_dict(self) -> dict:
        return {
            "file_path": self.file_path,
            "symbol_name": self.symbol_name,
            "symbol_type": self.symbol_type,
            "start_line": self.start_line,
            "end_line": self.end_line,
            "content": self.content,
        }

    def to_document(self) -> dict:
        return {
            "content": self.content,
            "metadata": {
                "file_path": self.file_path,
                "symbol_name": self.symbol_name,
                "symbol_type": self.symbol_type,
                "start_line": self.start_line,
                "end_line": self.end_line,
            },
        }
def chunk_python_code(code: str, file_path: str) -> list[CodeChunk]:
    """Split Python code into top-level function/class chunks."""
    tree = ast.parse(code)
    lines = code.splitlines()

    chunks = []

    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            symbol_type = "class"
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            symbol_type = "function"
        else:
            continue

        start_line = node.lineno
        end_line = getattr(node, "end_lineno", node.lineno)

        content = "\n".join(lines[start_line - 1:end_line])

        chunks.append(
            CodeChunk(
                file_path=file_path,
                symbol_name=node.name,
                symbol_type=symbol_type,
                start_line=start_line,
                end_line=end_line,
                content=content,
            )
        )

    return chunks  

if __name__ == "__main__":
    code = '''
import os

class Agent:
    def __init__(self):
        self.name = "agent"

    def run(self):
        return "running"

def add(a, b):
    return a + b

async def fetch_data():
    return "ok"
'''

    chunks = chunk_python_code(code, file_path="sample.py")

    for chunk in chunks:
        print("=" * 40)
        print("name:", chunk.symbol_name)
        print("type:", chunk.symbol_type)
        print("lines:", chunk.start_line, "-", chunk.end_line)
        print("file:", chunk.file_path)
        print(chunk.content)
        print()
    print("as dict:")
    for chunk in chunks:
        print(chunk.to_dict())
    print("as document:")
    for chunk in chunks:
        print(chunk.to_document())