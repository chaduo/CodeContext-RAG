from __future__ import annotations

import argparse
import json
from pathlib import Path

from agentic_retrieval import build_agentic_context
from run_agent_task import ROOT, load_issue, retrieve_context


MODES = ["grep_agent", "token_rag", "ast_rag", "doc_rag", "doc_rag_plus_ast", "agentic_rag"]


def _load_expected(case_dir: Path) -> dict:
    path = case_dir / "expected_context.json"
    if not path.exists():
        return {"expected_docs": [], "expected_symbols": [], "expected_constraints": []}
    return json.loads(path.read_text(encoding="utf-8"))


def _content_blob(items: list[dict]) -> str:
    parts = []
    for item in items:
        parts.append(str(item.get("file_path", "")))
        parts.append(str(item.get("symbol_name", "")))
        parts.append(str(item.get("content", "")))
    return "\n".join(parts)


def evaluate_context(case_dir: Path, mode: str, top_k: int) -> dict:
    issue = load_issue(case_dir)
    agentic_payload = None
    if mode == "agentic_rag":
        agentic_payload = build_agentic_context(case_dir, issue, top_k=top_k)
        context = agentic_payload["context"]
    else:
        context = retrieve_context(case_dir, issue, mode, top_k=top_k)
    expected = _load_expected(case_dir)

    returned_docs = {item.get("file_path") for item in context if item.get("source_type") == "knowledge_doc"}
    returned_symbols = {item.get("symbol_name") for item in context if item.get("symbol_name")}
    blob = _content_blob(context)

    expected_docs = set(expected.get("expected_docs", []))
    expected_symbols = set(expected.get("expected_symbols", []))
    expected_constraints = list(expected.get("expected_constraints", []))

    doc_hits = sorted(doc for doc in expected_docs if doc in returned_docs)
    symbol_hits = sorted(symbol for symbol in expected_symbols if symbol in returned_symbols)
    constraint_hits = sorted(text for text in expected_constraints if text in blob)

    row = {
        "case": case_dir.name,
        "mode": mode,
        "top_k": top_k,
        "context_count": len(context),
        "context_token_count": sum(len(item.get("content", "").split()) for item in context),
        "doc_hit": len(doc_hits),
        "doc_total": len(expected_docs),
        "symbol_hit": len(symbol_hits),
        "symbol_total": len(expected_symbols),
        "constraint_hit": len(constraint_hits),
        "constraint_total": len(expected_constraints),
        "doc_recall": len(doc_hits) / len(expected_docs) if expected_docs else None,
        "symbol_recall": len(symbol_hits) / len(expected_symbols) if expected_symbols else None,
        "constraint_recall": len(constraint_hits) / len(expected_constraints) if expected_constraints else None,
        "hits": {
            "docs": doc_hits,
            "symbols": symbol_hits,
            "constraints": constraint_hits,
        },
        "returned": [
            {
                "file_path": item.get("file_path"),
                "doc_id": item.get("doc_id"),
                "symbol_name": item.get("symbol_name"),
                "source_type": item.get("source_type"),
                "knowledge_source_type": item.get("knowledge_source_type"),
                "linked_symbols": item.get("linked_symbols", []),
                "score": round(float(item.get("score", 0.0)), 4),
            }
            for item in context
        ],
    }
    if agentic_payload:
        row["query_plan"] = agentic_payload["query_plan"]
        row["evidence_gate"] = agentic_payload["evidence_gate"]
        row["evidence_sufficient"] = agentic_payload["evidence_gate"]["evidence_sufficient"]
        row["retry_actions"] = agentic_payload["evidence_gate"]["retry_actions"]
    else:
        row["evidence_sufficient"] = (
            (row["doc_total"] == row["doc_hit"])
            and (row["symbol_total"] == row["symbol_hit"])
            and (row["constraint_total"] == row["constraint_hit"])
        )
    return row


def summarize(rows: list[dict]) -> dict:
    by_mode = {}
    for mode in sorted({row["mode"] for row in rows}):
        mode_rows = [row for row in rows if row["mode"] == mode]
        doc_rows = [row for row in mode_rows if row["doc_total"]]
        symbol_rows = [row for row in mode_rows if row["symbol_total"]]
        constraint_rows = [row for row in mode_rows if row["constraint_total"]]
        by_mode[mode] = {
            "cases": len(mode_rows),
            "doc_recall_avg": _avg(row["doc_recall"] for row in doc_rows),
            "symbol_recall_avg": _avg(row["symbol_recall"] for row in symbol_rows),
            "constraint_recall_avg": _avg(row["constraint_recall"] for row in constraint_rows),
            "context_token_count_avg": _avg(row["context_token_count"] for row in mode_rows),
            "evidence_sufficient_count": sum(1 for row in mode_rows if row.get("evidence_sufficient")),
            "all_context_requirements_met": sum(
                1
                for row in mode_rows
                if (row["doc_total"] == row["doc_hit"])
                and (row["symbol_total"] == row["symbol_hit"])
                and (row["constraint_total"] == row["constraint_hit"])
            ),
        }
    return by_mode


def _avg(values) -> float | None:
    vals = [v for v in values if v is not None]
    if not vals:
        return None
    return round(sum(vals) / len(vals), 4)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases-dir", default="eval-harness/cases")
    parser.add_argument("--modes", nargs="*", default=MODES)
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--output", default="reports/W6_CONTEXT_METRICS.json")
    args = parser.parse_args()

    cases_dir = ROOT / args.cases_dir
    case_dirs = sorted(path for path in cases_dir.iterdir() if path.is_dir())
    rows = [
        evaluate_context(case_dir, mode, args.top_k)
        for case_dir in case_dirs
        for mode in args.modes
    ]
    payload = {
        "metric_definitions": {
            "doc_recall": "expected knowledge docs returned in top-k / expected docs",
            "symbol_recall": "expected code symbols returned in top-k / expected symbols",
            "constraint_recall": "expected constraint strings present in returned context / expected constraints",
            "evidence_sufficient": "whether all expected docs, symbols, and constraints are present before coding",
            "context_token_count": "approximate whitespace token count of returned context content",
            "all_context_requirements_met": "case count where all expected docs, symbols, and constraints are present",
        },
        "summary": summarize(rows),
        "results": rows,
    }

    text = json.dumps(payload, ensure_ascii=False, indent=2)
    print(text)
    if args.output:
        output = ROOT / args.output
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
