from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RAG_BASELINE_DIR = ROOT / "rag-baseline"
HARNESS_DIR = ROOT / "eval-harness"
sys.path.insert(0, str(RAG_BASELINE_DIR))
sys.path.insert(0, str(HARNESS_DIR))

from baseline import build_chunks, read_documents, retrieve, tokenize  # noqa: E402
from ast_guard import check_edit  # noqa: E402


@dataclass
class Patch:
    target_file: str
    new_content: str


def load_issue(case_dir: Path) -> str:
    return (case_dir / "issue.md").read_text(encoding="utf-8")


def retrieve_context(case_dir: Path, issue: str, mode: str, top_k: int = 3) -> list[dict]:
    if mode == "no_rag":
        return []
    if mode == "agentic_rag":
        from agentic_retrieval import hybrid_retrieve

        _, context = hybrid_retrieve(case_dir, issue, top_k=top_k)
        return context
    if mode == "grep_agent":
        return grep_context(case_dir / "repo_before", issue, top_k=top_k)
    if mode == "doc_rag":
        return retrieve_knowledge_context(case_dir, issue, top_k=top_k)
    if mode == "doc_rag_plus_ast":
        return retrieve_knowledge_context(case_dir, issue, top_k=2) + retrieve_code_context(
            case_dir, issue, use_ast=True, top_k=top_k
        )
    use_ast = mode == "ast_rag"
    return retrieve_code_context(case_dir, issue, use_ast=use_ast, top_k=top_k)


def add_source_type(chunks: list[dict], source_type: str) -> list[dict]:
    return [{**chunk, "source_type": source_type} for chunk in chunks]


def retrieve_code_context(case_dir: Path, issue: str, use_ast: bool, top_k: int = 3) -> list[dict]:
    docs = read_documents(case_dir / "repo_before")
    chunks = build_chunks(docs, use_ast=use_ast)
    return add_source_type(retrieve(issue, chunks, top_k=top_k), "code_symbol" if use_ast else "code_token")


def retrieve_knowledge_context(case_dir: Path, issue: str, top_k: int = 3) -> list[dict]:
    ragflow_context = retrieve_ragflow_knowledge_context(case_dir, issue, top_k=top_k)
    local_context = retrieve_local_knowledge_context(case_dir, issue, top_k=top_k)
    if ragflow_context and local_context:
        return _merge_context_results(local_context, ragflow_context, top_k=top_k)
    if ragflow_context:
        return ragflow_context[:top_k]
    return local_context


def retrieve_local_knowledge_context(case_dir: Path, issue: str, top_k: int = 3) -> list[dict]:
    knowledge_dir = case_dir / "knowledge"
    if not knowledge_dir.exists():
        return []
    docs, metadata_by_path = read_knowledge_documents(knowledge_dir)
    doc_text_by_path = {doc["path"]: doc["text"] for doc in docs}
    chunks = build_chunks(docs, use_ast=False)
    results = retrieve(issue, chunks, top_k=top_k)
    enriched = []
    for item in results:
        metadata = metadata_by_path.get(item["file_path"], {})
        enriched.append(
            {
                **item,
                "content": doc_text_by_path.get(item["file_path"], item.get("content", "")),
                "doc_id": metadata.get("doc_id"),
                "knowledge_source_type": metadata.get("source_type"),
                "tags": metadata.get("tags", []),
                "linked_symbols": metadata.get("linked_symbols", []),
                "constraints": metadata.get("constraints", []),
                "content_hash": metadata.get("content_hash"),
                "status": metadata.get("status"),
            }
        )
    return add_source_type(enriched, "knowledge_doc")


def _merge_context_results(primary: list[dict], secondary: list[dict], top_k: int) -> list[dict]:
    merged: dict[tuple[str, str, str], dict] = {}
    for item in secondary + primary:
        key = (
            str(item.get("source_type", "")),
            str(item.get("file_path", "")),
            str(item.get("symbol_name", "")),
        )
        current = merged.get(key)
        if current is None or float(item.get("score", 0.0)) >= float(current.get("score", 0.0)):
            merged[key] = _merge_duplicate_context(current, item)
        elif current is not None:
            merged[key] = _merge_duplicate_context(current, item)
    return sorted(
        merged.values(),
        key=lambda item: (
            int(bool(item.get("constraints")) or bool(item.get("linked_symbols"))),
            float(item.get("score", 0.0)),
        ),
        reverse=True,
    )[:top_k]


def _merge_duplicate_context(current: dict | None, item: dict) -> dict:
    if current is None:
        return item
    merged = {**current, **item}
    for key in ["tags", "linked_symbols", "constraints"]:
        merged[key] = _unique_list(current.get(key, []) + item.get(key, []))
    backends = _unique_list(
        [
            value
            for value in [current.get("retrieval_backend"), item.get("retrieval_backend")]
            if value
        ]
    )
    if backends:
        merged["retrieval_backend"] = "+".join(backends)
    if current.get("doc_id") and item.get("doc_id") and current.get("doc_id") != item.get("doc_id"):
        merged["ragflow_doc_id"] = current.get("doc_id") if current.get("retrieval_backend") == "ragflow" else item.get("doc_id")
    return merged


def _unique_list(values: list) -> list:
    seen = set()
    result = []
    for value in values:
        text = str(value)
        if not text or text in seen:
            continue
        seen.add(text)
        result.append(value)
    return result


def retrieve_ragflow_knowledge_context(case_dir: Path, issue: str, top_k: int = 3) -> list[dict]:
    try:
        from ragflow_client import retrieve_from_ragflow

        results = retrieve_from_ragflow(issue, top_k=top_k)
    except Exception as error:
        if bool(os.getenv("RAGFLOW_STRICT")):
            raise
        return []

    if not results:
        return []

    metadata_by_path = {}
    knowledge_dir = case_dir / "knowledge"
    if knowledge_dir.exists():
        _, metadata_by_path = read_knowledge_documents(knowledge_dir)

    enriched = []
    for item in results:
        metadata = _match_knowledge_metadata(item.get("file_path", ""), metadata_by_path)
        enriched.append(
            {
                **item,
                "doc_id": item.get("doc_id") or metadata.get("doc_id"),
                "knowledge_source_type": item.get("knowledge_source_type") or metadata.get("source_type"),
                "tags": item.get("tags") or metadata.get("tags", []),
                "linked_symbols": item.get("linked_symbols") or metadata.get("linked_symbols", []),
                "constraints": item.get("constraints") or metadata.get("constraints", []),
                "content_hash": item.get("content_hash") or metadata.get("content_hash"),
                "status": item.get("status") or metadata.get("status"),
                "source_type": "knowledge_doc",
                "retrieval_backend": "ragflow",
            }
        )
    return enriched


def _match_knowledge_metadata(file_path: str, metadata_by_path: dict[str, dict]) -> dict:
    if not file_path:
        return {}
    if file_path in metadata_by_path:
        return metadata_by_path[file_path]
    name = Path(file_path).name
    if name in metadata_by_path:
        return metadata_by_path[name]
    for source_uri, metadata in metadata_by_path.items():
        if Path(source_uri).name == name:
            return metadata
    return {}


def read_knowledge_documents(knowledge_dir: Path) -> tuple[list[dict], dict[str, dict]]:
    manifest_path = knowledge_dir / "manifest.json"
    if not manifest_path.exists():
        docs = read_documents(knowledge_dir)
        return docs, {}

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        docs = read_documents(knowledge_dir)
        return docs, {}

    docs = []
    metadata_by_path = {}
    for entry in manifest.get("entries", []):
        if entry.get("status", "active") != "active":
            continue
        source_uri = entry.get("source_uri")
        if not source_uri:
            continue
        path = knowledge_dir / source_uri
        if not path.exists() or not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        docs.append({"path": source_uri, "text": text})
        metadata_by_path[source_uri] = entry
    return docs, metadata_by_path


def grep_context(repo_dir: Path, issue: str, top_k: int = 3) -> list[dict]:
    docs = read_documents(repo_dir)
    query_terms = {term for term in tokenize(issue) if len(term) >= 3}
    scored = []

    for doc in docs:
        text = doc["text"]
        text_terms = tokenize(text)
        score = sum(1 for term in text_terms if term in query_terms)
        if score == 0:
            continue
        scored.append(
            {
                "file_path": doc["path"],
                "chunk_id": 0,
                "content": text[:1200],
                "score": float(score),
                "source_type": "code_grep",
            }
        )

    return sorted(scored, key=lambda item: item["score"], reverse=True)[:top_k]


def format_context(chunks: list[dict]) -> str:
    parts = []
    for index, chunk in enumerate(chunks, start=1):
        header = f"[{index}] file={chunk['file_path']}"
        if chunk.get("symbol_name"):
            header += (
                f" symbol={chunk['symbol_name']}"
                f" type={chunk['symbol_type']}"
                f" lines={chunk['start_line']}-{chunk['end_line']}"
            )
        parts.append(header + "\n" + chunk.get("content", "")[:800])
    return "\n\n".join(parts)


def generate_patch(case_dir: Path, mode: str, context: list[dict]) -> Patch | None:
    if mode == "no_rag":
        return None

    case_name = case_dir.name
    if case_name == "case_001_safe_divide":
        return generate_safe_divide_patch(mode, context)
    if case_name == "case_002_normalize_username":
        return generate_normalize_username_patch(mode, context)
    if case_name == "case_003_display_name_fallback":
        return generate_display_name_patch(mode, context)
    if case_name == "case_004_empty_title_sentiment":
        return generate_empty_title_sentiment_patch(mode, context)

    return None


def generate_safe_divide_patch(mode: str, context: list[dict]) -> Patch | None:
    target = "math_utils.py"

    if mode == "token_rag":
        return Patch(
            target_file=target,
            new_content=(
                "def safe_divide(a, b):\n"
                "    if b == 0\n"
                "        return None\n"
                "    return a / b\n"
            ),
        )

    if mode == "grep_agent":
        has_target_file = any(chunk.get("file_path") == target for chunk in context)
        if not has_target_file:
            return None
        return Patch(
            target_file=target,
            new_content=(
                "def safe_divide(a, b):\n"
                "    if b == 0:\n"
                "        return None\n"
                "    return a / b\n"
            ),
        )

    has_target_symbol = any(chunk.get("symbol_name") == "safe_divide" for chunk in context)
    if not has_target_symbol:
        return None

    return Patch(
        target_file=target,
        new_content=(
            "def safe_divide(a, b):\n"
            "    if b == 0:\n"
            "        return None\n"
            "    return a / b\n"
        ),
    )


def generate_normalize_username_patch(mode: str, context: list[dict]) -> Patch | None:
    target = "user_utils.py"

    if mode == "token_rag":
        return Patch(
            target_file=target,
            new_content=(
                "def normalize_username(name):\n"
                "    name = name.strip().lower()\n"
                "    if not name:\n"
                "        return 'anonymous'\n"
            ),
        )

    if mode == "grep_agent":
        has_target_file = any(chunk.get("file_path") == target for chunk in context)
        if not has_target_file:
            return None
        return Patch(
            target_file=target,
            new_content=(
                "def normalize_username(name):\n"
                "    name = name.strip().lower()\n"
                "    if not name:\n"
                "        return \"anonymous\"\n"
                "    return name\n"
            ),
        )

    has_target_symbol = any(chunk.get("symbol_name") == "normalize_username" for chunk in context)
    if not has_target_symbol:
        return None

    return Patch(
        target_file=target,
        new_content=(
            "def normalize_username(name):\n"
            "    name = name.strip().lower()\n"
            "    if not name:\n"
            "        return \"anonymous\"\n"
            "    return name\n"
        ),
    )


def generate_display_name_patch(mode: str, context: list[dict]) -> Patch | None:
    target = "user_profile.py"

    if mode == "grep_agent":
        top_file = context[0].get("file_path") if context else ""
        if top_file != "display_templates.py":
            return None
        return Patch(
            target_file="display_templates.py",
            new_content=(
                "GUEST_LABEL = \"Guest\"\n\n\n"
                "def profile_summary_template():\n"
                "    return \"Guest\"\n\n\n"
                "def blank_profile_message():\n"
                "    return \"Guest\"\n"
            ),
        )

    if mode == "token_rag":
        has_target_file = any(chunk.get("file_path") == target for chunk in context)
        if not has_target_file:
            return None
        return Patch(
            target_file=target,
            new_content=(
                "def prepare_display_name(profile):\n"
                "    nickname = profile.get(\"nickname\", \"Guest\")\n"
                "    return nickname\n"
            ),
        )

    has_target_symbol = any(chunk.get("symbol_name") == "prepare_display_name" for chunk in context)
    if not has_target_symbol:
        return None

    return Patch(
        target_file=target,
        new_content=(
            "def prepare_display_name(profile):\n"
            "    nickname = profile.get(\"nickname\", \"\")\n"
            "    nickname = nickname.strip()\n"
            "    if not nickname:\n"
            "        return \"Guest\"\n"
            "    return nickname\n"
        ),
    )


def generate_empty_title_sentiment_patch(mode: str, context: list[dict]) -> Patch | None:
    target = "sentiment_pipeline.py"

    has_target_symbol = any(chunk.get("symbol_name") == "build_sentiment_input" for chunk in context)
    has_experiment_constraint = any(
        "body[:80]" in chunk.get("content", "")
        or "body 80" in chunk.get("content", "")
        or "body preview" in chunk.get("content", "")
        or "正文前 80 字" in chunk.get("content", "")
        for chunk in context
    )

    if mode == "grep_agent":
        has_title_file = any(chunk.get("file_path") == target for chunk in context)
        if not has_title_file:
            return None
        return Patch(
            target_file=target,
            new_content=(
                "def build_sentiment_input(news_item):\n"
                "    title = news_item.get(\"title\", \"\")\n"
                "    if not title:\n"
                "        return None\n"
                "    return title.strip()\n"
            ),
        )

    if mode == "token_rag":
        has_target_file = any(chunk.get("file_path") == target for chunk in context)
        if not has_target_file:
            return None
        return Patch(
            target_file=target,
            new_content=(
                "def build_sentiment_input(news_item):\n"
                "    title = news_item.get(\"title\", \"\")\n"
                "    body = news_item.get(\"body\", \"\")\n"
                "    return title or body\n"
            ),
        )

    if mode == "ast_rag":
        if not has_target_symbol:
            return None
        return Patch(
            target_file=target,
            new_content=(
                "def build_sentiment_input(news_item):\n"
                "    title = news_item.get(\"title\", \"\")\n"
                "    title = title.strip()\n"
                "    if not title:\n"
                "        return \"unknown\"\n"
                "    return title\n"
            ),
        )

    if mode == "doc_rag":
        return None

    if not has_target_symbol or not has_experiment_constraint:
        return None

    return Patch(
        target_file=target,
        new_content=(
            "def build_sentiment_input(news_item):\n"
            "    title = news_item.get(\"title\", \"\")\n"
            "    title = title.strip()\n"
            "    if title:\n"
            "        return title\n"
            "    body = news_item.get(\"body\", \"\")\n"
            "    body = body.strip()\n"
            "    if body:\n"
            "        return body[:80]\n"
            "    return \"unknown\"\n"
        ),
    )


def copy_case_repo(case_dir: Path) -> Path:
    work_dir = Path(tempfile.mkdtemp(prefix="codecontext-case-"))
    shutil.copytree(case_dir / "repo_before", work_dir / "repo", dirs_exist_ok=True)
    shutil.copytree(case_dir / "tests", work_dir / "repo" / "tests", dirs_exist_ok=True)
    return work_dir


def apply_patch_with_guard(repo_dir: Path, patch: Patch | None) -> tuple[bool, str]:
    if patch is None:
        return True, "no patch generated"

    target_path = repo_dir / patch.target_file
    original = target_path.read_text(encoding="utf-8")
    accepted, reason = check_edit(original, patch.new_content, file_path=target_path)
    if not accepted:
        return False, reason

    target_path.write_text(patch.new_content, encoding="utf-8")
    return True, "patch applied"


def run_tests(repo_dir: Path) -> tuple[bool, str]:
    result = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
        cwd=repo_dir,
        text=True,
        capture_output=True,
        timeout=20,
    )
    output = (result.stdout + "\n" + result.stderr).strip()
    return result.returncode == 0, output


def run_case(case_dir: Path, mode: str) -> dict:
    issue = load_issue(case_dir)
    context = retrieve_context(case_dir, issue, mode)
    patch = generate_patch(case_dir, mode, context)
    work_dir = copy_case_repo(case_dir)
    repo_dir = work_dir / "repo"

    guard_ok, guard_reason = apply_patch_with_guard(repo_dir, patch)
    tests_ok = False
    test_output = ""
    if guard_ok:
        tests_ok, test_output = run_tests(repo_dir)

    return {
        "case": case_dir.name,
        "mode": mode,
        "context_count": len(context),
        "context": [
            {
                "file_path": item.get("file_path"),
                "symbol_name": item.get("symbol_name"),
                "source_type": item.get("source_type"),
                "score": round(float(item.get("score", 0.0)), 4),
            }
            for item in context
        ],
        "patch_generated": patch is not None,
        "guard_ok": guard_ok,
        "guard_reason": guard_reason,
        "tests_ok": tests_ok,
        "test_output": test_output[-1200:],
        "work_dir": str(work_dir),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", required=True)
    parser.add_argument(
        "--mode",
        choices=[
            "no_rag",
            "grep_agent",
            "token_rag",
            "ast_rag",
            "doc_rag",
            "doc_rag_plus_ast",
            "agentic_rag",
        ],
        required=True,
    )
    args = parser.parse_args()

    result = run_case(ROOT / args.case, args.mode)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
