from __future__ import annotations

import argparse
import json
from pathlib import Path

from run_agent_task import ROOT, load_issue, retrieve_context


def load_json(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def verify_manifest(case_dir: Path) -> dict:
    knowledge_dir = case_dir / "knowledge"
    manifest_path = knowledge_dir / "manifest.json"
    manifest = load_json(manifest_path)
    entries = manifest.get("entries", [])

    missing_files = []
    hash_mismatches = []
    missing_metadata = []
    inactive_entries = []

    for entry in entries:
        source_uri = entry.get("source_uri", "")
        file_path = knowledge_dir / source_uri
        if entry.get("status", "active") != "active":
            inactive_entries.append(source_uri)
        if not file_path.exists():
            missing_files.append(source_uri)
            continue
        text = file_path.read_text(encoding="utf-8", errors="ignore")
        # Keep the hash check local to avoid importing the ingestion script at runtime.
        import hashlib

        actual_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if entry.get("content_hash") != actual_hash:
            hash_mismatches.append(source_uri)
        required = ["doc_id", "source_type", "source_uri", "project", "tags", "linked_symbols"]
        missing = [key for key in required if key not in entry or entry.get(key) in ("", [], None)]
        if missing:
            missing_metadata.append({"source_uri": source_uri, "missing": missing})

    return {
        "manifest_path": str(manifest_path),
        "manifest_exists": manifest_path.exists(),
        "entry_count": len(entries),
        "missing_files": missing_files,
        "hash_mismatches": hash_mismatches,
        "missing_metadata": missing_metadata,
        "inactive_entries": inactive_entries,
        "ok": (
            manifest_path.exists()
            and bool(entries)
            and not missing_files
            and not hash_mismatches
            and not missing_metadata
        ),
    }


def evaluate_retrieval_qa(case_dir: Path, mode: str, top_k: int, question: str | None = None) -> dict:
    expected = load_json(case_dir / "expected_context.json")
    query = question or load_issue(case_dir)
    context = retrieve_context(case_dir, query, mode, top_k=top_k)

    returned_docs = {item.get("file_path") for item in context if item.get("source_type") == "knowledge_doc"}
    linked_symbols = {
        symbol
        for item in context
        for symbol in item.get("linked_symbols", [])
        if symbol
    }
    returned_symbols = {
        item.get("symbol_name")
        for item in context
        if item.get("symbol_name")
    }
    blob = "\n".join(
        [
            str(item.get("file_path", ""))
            + "\n"
            + str(item.get("symbol_name", ""))
            + "\n"
            + str(item.get("linked_symbols", ""))
            + "\n"
            + str(item.get("constraints", ""))
            + "\n"
            + str(item.get("content", ""))
            for item in context
        ]
    )

    expected_docs = set(expected.get("expected_docs", []))
    expected_symbols = set(expected.get("expected_symbols", []))
    expected_symbol_refs = {
        ref
        for symbol in expected_symbols
        for ref in linked_symbols
        if ref.endswith(f"::{symbol}")
    }
    expected_constraints = expected.get("expected_constraints", [])

    doc_hits = sorted(doc for doc in expected_docs if doc in returned_docs)
    symbol_hits = sorted(symbol for symbol in expected_symbols if symbol in returned_symbols)
    linked_symbol_hits = sorted(expected_symbol_refs)
    constraint_hits = sorted(text for text in expected_constraints if text in blob)

    return {
        "case": case_dir.name,
        "mode": mode,
        "top_k": top_k,
        "question": query.strip(),
        "doc_recall": len(doc_hits) / len(expected_docs) if expected_docs else None,
        "symbol_recall": len(symbol_hits) / len(expected_symbols) if expected_symbols else None,
        "linked_symbol_recall": (
            len(linked_symbol_hits) / len(expected_symbols) if expected_symbols else None
        ),
        "constraint_recall": (
            len(constraint_hits) / len(expected_constraints) if expected_constraints else None
        ),
        "hits": {
            "docs": doc_hits,
            "symbols": symbol_hits,
            "linked_symbols": linked_symbol_hits,
            "constraints": constraint_hits,
        },
        "returned": [
            {
                "file_path": item.get("file_path"),
                "doc_id": item.get("doc_id"),
                "source_type": item.get("source_type"),
                "knowledge_source_type": item.get("knowledge_source_type"),
                "tags": item.get("tags", []),
                "linked_symbols": item.get("linked_symbols", []),
                "score": round(float(item.get("score", 0.0)), 4),
            }
            for item in context
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", default="eval-harness/cases/case_004_empty_title_sentiment")
    parser.add_argument("--mode", default="doc_rag_plus_ast")
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--question", default="")
    parser.add_argument("--output", default="reports/W8_KNOWLEDGE_QA.json")
    args = parser.parse_args()

    case_dir = ROOT / args.case
    manifest_check = verify_manifest(case_dir)
    qa = evaluate_retrieval_qa(
        case_dir,
        args.mode,
        args.top_k,
        question=args.question or None,
    )
    payload = {
        "ok": manifest_check["ok"]
        and qa.get("doc_recall") == 1.0
        and (qa.get("symbol_recall") == 1.0 or qa.get("linked_symbol_recall") == 1.0)
        and qa.get("constraint_recall") == 1.0,
        "manifest_check": manifest_check,
        "qa": qa,
    }

    text = json.dumps(payload, ensure_ascii=False, indent=2)
    print(text)
    if args.output:
        output = ROOT / args.output
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text + "\n", encoding="utf-8")
    if not payload["ok"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
