from __future__ import annotations

import argparse
from pathlib import Path

from agentic_retrieval import build_agentic_context
from run_agent_task import ROOT, load_issue, retrieve_context


def _format_item(index: int, item: dict) -> str:
    source_type = item.get("source_type") or "unknown"
    file_path = item.get("file_path") or ""
    score = float(item.get("score", 0.0))
    header = f"### {index}. {source_type}: {file_path} (score={score:.4f})"

    symbol = item.get("symbol_name")
    if symbol:
        header += (
            f"\n- symbol: {symbol}"
            f"\n- type: {item.get('symbol_type')}"
            f"\n- lines: {item.get('start_line')}-{item.get('end_line')}"
        )
    if item.get("doc_id"):
        header += f"\n- doc_id: {item.get('doc_id')}"
    if item.get("ragflow_doc_id"):
        header += f"\n- ragflow_doc_id: {item.get('ragflow_doc_id')}"
    if item.get("retrieval_backend"):
        header += f"\n- retrieval_backend: {item.get('retrieval_backend')}"
    if item.get("knowledge_source_type"):
        header += f"\n- knowledge_type: {item.get('knowledge_source_type')}"
    if item.get("tags"):
        header += f"\n- tags: {', '.join(item.get('tags', []))}"
    if item.get("linked_symbols"):
        header += f"\n- linked_symbols: {', '.join(item.get('linked_symbols', []))}"
    if item.get("constraints"):
        header += "\n- constraints:\n" + "\n".join(
            f"  - {constraint}" for constraint in item.get("constraints", [])[:5]
        )

    content = (item.get("content") or "").strip()
    if len(content) > 1200:
        content = content[:1200].rstrip() + "\n..."
    return f"{header}\n\n```text\n{content}\n```"


def build_context_pack(case_dir: Path, mode: str = "doc_rag_plus_ast", top_k: int = 3) -> str:
    issue = load_issue(case_dir)
    query_plan_text = ""
    evidence_gate_text = ""
    if mode == "agentic_rag":
        payload = build_agentic_context(case_dir, issue, top_k=top_k)
        context = payload["context"]
        plan = payload["query_plan"]
        gate = payload["evidence_gate"]
        query_plan_text = (
            "## Query Plan\n\n"
            f"- doc_queries: {len(plan.get('doc_queries', []))}\n"
            f"- code_queries: {len(plan.get('code_queries', []))}\n"
            f"- issue_queries: {len(plan.get('issue_queries', []))}\n"
            f"- candidate_symbols: {', '.join(plan.get('candidate_symbols', [])) or '(none)'}\n"
            f"- candidate_files: {', '.join(plan.get('candidate_files', [])) or '(none)'}\n\n"
        )
        evidence_gate_text = (
            "## Evidence Gate\n\n"
            f"- evidence_sufficient: {gate.get('evidence_sufficient')}\n"
            f"- doc_recall: {gate.get('doc_recall')}\n"
            f"- symbol_recall: {gate.get('symbol_recall')}\n"
            f"- constraint_recall: {gate.get('constraint_recall')}\n"
            f"- context_token_count: {gate.get('context_token_count')}\n"
            f"- missing: {gate.get('missing')}\n\n"
        )
    else:
        context = retrieve_context(case_dir, issue, mode, top_k=top_k)
    items = "\n\n".join(_format_item(i, item) for i, item in enumerate(context, start=1))

    return (
        "# Agent Context Pack\n\n"
        "This context pack was retrieved before the coding agent starts. "
        "Use it as a planning hint, then verify file contents with read_file before editing.\n\n"
        "## Task\n\n"
        f"{issue.strip()}\n\n"
        f"{query_plan_text}"
        f"{evidence_gate_text}"
        "## Retrieved Context\n\n"
        f"{items if items else '(no context retrieved)'}\n\n"
        "## Working Rules\n\n"
        "- Treat knowledge documents as constraints, not code to edit.\n"
        "- Prefer candidate code symbols for the first files to inspect.\n"
        "- Use read_file before edit_file or write_file.\n"
        "- Run the relevant tests after editing.\n"
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", required=True, help="Case path relative to project root")
    parser.add_argument("--mode", default="doc_rag_plus_ast")
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--output", default="")
    args = parser.parse_args()

    text = build_context_pack(ROOT / args.case, mode=args.mode, top_k=args.top_k)
    if args.output:
        output = ROOT / args.output
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
