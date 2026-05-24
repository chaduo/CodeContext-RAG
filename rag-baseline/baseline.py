import ast
import math
import re
import sys
from collections import Counter
from pathlib import Path


DATA_DIR = Path(__file__).parent / "data"
CHUNK_SIZE = 80
CHUNK_OVERLAP = 20


def read_documents(data_dir: Path) -> list[dict]:
    docs = []
    for path in sorted(data_dir.rglob("*")):
        if not path.is_file():
            continue
        if path.suffix.lower() not in {".txt", ".md", ".py"}:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        docs.append({"path": str(path.relative_to(data_dir)), "text": text})
    return docs


def tokenize(text: str) -> list[str]:
    return re.findall(r"[A-Za-z_][A-Za-z0-9_]*|[\u4e00-\u9fff]", text.lower())


def chunk_document(doc: dict) -> list[dict]:
    tokens = tokenize(doc["text"])
    chunks = []
    if not tokens:
        return chunks

    step = max(1, CHUNK_SIZE - CHUNK_OVERLAP)
    for start in range(0, len(tokens), step):
        end = min(start + CHUNK_SIZE, len(tokens))
        chunk_tokens = tokens[start:end]
        chunks.append(
            {
                "file_path": doc["path"],
                "chunk_id": len(chunks),
                "start_token": start,
                "end_token": end,
                "content": " ".join(chunk_tokens),
            }
        )
        if end == len(tokens):
            break
    return chunks


def chunk_python_document_by_ast(doc: dict) -> list[dict]:
    """Split a Python file into top-level class/function/method chunks."""
    code = doc["text"]

    try:
        tree = ast.parse(code)
    except SyntaxError:
        return chunk_document(doc)

    lines = code.splitlines()
    chunks = []

    def add_symbol_chunk(node, symbol_name: str, symbol_type: str) -> None:
        start_line = node.lineno
        end_line = getattr(node, "end_lineno", node.lineno)
        content = "\n".join(lines[start_line - 1:end_line])
        chunks.append(
            {
                "file_path": doc["path"],
                "chunk_id": len(chunks),
                "symbol_name": symbol_name,
                "symbol_type": symbol_type,
                "start_line": start_line,
                "end_line": end_line,
                "content": content,
            }
        )

    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            add_symbol_chunk(node, node.name, "class")
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    add_symbol_chunk(child, f"{node.name}.{child.name}", "method")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            add_symbol_chunk(node, node.name, "function")

    return chunks


def build_chunks(docs: list[dict], use_ast: bool = True) -> list[dict]:
    chunks = []
    for doc in docs:
        if use_ast and doc["path"].endswith(".py"):
            chunks.extend(chunk_python_document_by_ast(doc))
        else:
            chunks.extend(chunk_document(doc))
    return chunks


def embed(text: str) -> Counter:
    return Counter(tokenize(text))


def searchable_text(chunk: dict) -> str:
    if "symbol_name" not in chunk:
        return chunk["content"]

    short_symbol = chunk["symbol_name"].split(".")[-1]
    symbol_text = " ".join(
        [
            chunk["file_path"],
            chunk["symbol_name"],
            short_symbol,
            short_symbol,
            chunk["symbol_type"],
        ]
    )
    return symbol_text + "\n" + chunk["content"]


def expand_query(query: str) -> str:
    extra_terms = []
    if "主循环" in query or "循环" in query:
        extra_terms.extend(
            [
                "while",
                "true",
                "loop",
                "tool_calls",
                "next",
                "round",
                "continue",
                "break",
                "_chat_anthropic",
                "_chat_openai",
            ]
        )
    return query + " " + " ".join(extra_terms)


def cosine(a: Counter, b: Counter) -> float:
    common = set(a) & set(b)
    dot = sum(a[t] * b[t] for t in common)
    norm_a = math.sqrt(sum(v * v for v in a.values()))
    norm_b = math.sqrt(sum(v * v for v in b.values()))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def retrieve(query: str, chunks: list[dict], top_k: int = 5) -> list[dict]:
    expanded_query = expand_query(query)
    query_vec = embed(expanded_query)
    query_tokens = set(tokenize(expanded_query))
    scored = []
    for chunk in chunks:
        score = cosine(query_vec, embed(searchable_text(chunk)))
        if "symbol_name" in chunk:
            short_symbol = chunk["symbol_name"].split(".")[-1].lower()
            if short_symbol in query_tokens:
                score += 0.2
        scored.append({**chunk, "score": score})
    return sorted(scored, key=lambda item: item["score"], reverse=True)[:top_k]


def format_chunk_header(i: int, chunk: dict) -> str:
    if "symbol_name" in chunk:
        return (
            f"[{i}] score={chunk['score']:.4f} "
            f"file={chunk['file_path']} "
            f"symbol={chunk['symbol_name']} "
            f"type={chunk['symbol_type']} "
            f"lines={chunk['start_line']}-{chunk['end_line']}"
        )

    return (
        f"[{i}] score={chunk['score']:.4f} "
        f"file={chunk['file_path']} "
        f"tokens={chunk['start_token']}-{chunk['end_token']}"
    )


def main() -> None:
    query = " ".join(sys.argv[1:]).strip()
    if not query:
        print('Usage: python baseline.py "your question"')
        return

    docs = read_documents(DATA_DIR)
    chunks = build_chunks(docs, use_ast=True)

    print(f"docs: {len(docs)}")
    print(f"chunks: {len(chunks)}")
    print(f"query: {query}")
    print("=" * 60)

    for i, chunk in enumerate(retrieve(query, chunks, top_k=5), start=1):
        print(format_chunk_header(i, chunk))
        print(chunk["content"][:500])
        print("-" * 60)


if __name__ == "__main__":
    main()
