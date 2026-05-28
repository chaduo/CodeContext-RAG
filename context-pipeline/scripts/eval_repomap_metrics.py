from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = ROOT.parent
AGENT_LAB = PROJECT_ROOT / "agent-lab"
sys.path.insert(0, str(AGENT_LAB))

from run_agent_task import load_issue, retrieve_context  # noqa: E402


def evaluate(cases_dir: Path, top_k: int = 3) -> dict:
    cases = [path for path in sorted(cases_dir.iterdir()) if path.is_dir()]
    rows = []
    for case_dir in cases:
        issue = load_issue(case_dir)
        expected = _load_json(case_dir / "expected_context.json")
        expected_symbols = set(expected.get("expected_symbols", []))
        grep_context = retrieve_context(case_dir, issue, "grep_agent", top_k=top_k)
        ast_context = retrieve_context(case_dir, issue, "ast_rag", top_k=top_k)
        doc_ast_context = retrieve_context(case_dir, issue, "doc_rag_plus_ast", top_k=top_k)

        grep_files = _unique_existing_files(case_dir, grep_context)
        full_file_tokens = sum(_token_count((case_dir / "repo_before" / file).read_text(encoding="utf-8")) for file in grep_files)
        ast_tokens = sum(_token_count(item.get("content", "")) for item in ast_context)
        doc_ast_tokens = sum(_token_count(item.get("content", "")) for item in doc_ast_context)

        # First-round context acquisition estimate:
        # file-level grep needs 1 search + N file reads; Repo-Map/AST gives the
        # target symbol/file in the context pack, so the agent normally starts
        # with one target read.
        file_level_tool_calls = 1 + len(grep_files)
        repomap_tool_calls = 1 if expected_symbols else 0

        rows.append(
            {
                "case": case_dir.name,
                "expected_symbols": sorted(expected_symbols),
                "grep_files": grep_files,
                "grep_symbol_hit": _symbol_hit(grep_context, expected_symbols),
                "ast_symbol_hit": _symbol_hit(ast_context, expected_symbols),
                "doc_ast_symbol_hit": _symbol_hit(doc_ast_context, expected_symbols),
                "full_file_context_tokens": full_file_tokens,
                "ast_symbol_context_tokens": ast_tokens,
                "doc_ast_context_tokens": doc_ast_tokens,
                "file_level_tool_calls_est": file_level_tool_calls,
                "repomap_tool_calls_est": repomap_tool_calls,
            }
        )

    w9_suite = _load_json(PROJECT_ROOT / "reports" / "W9_AGENTIC_SUITE_RESULT.json")
    w12 = _load_json(PROJECT_ROOT / "reports" / "W12_RETRIEVAL_COMPARISON.json")
    summary = {
        "cases": len(rows),
        "top_k": top_k,
        "grep_target_symbol_hit@k": _avg(row["grep_symbol_hit"] for row in rows),
        "ast_target_symbol_hit@k": _avg(row["ast_symbol_hit"] for row in rows),
        "doc_ast_target_symbol_hit@k": _avg(row["doc_ast_symbol_hit"] for row in rows),
        "avg_full_file_context_tokens": _avg_number(row["full_file_context_tokens"] for row in rows),
        "avg_ast_symbol_context_tokens": _avg_number(row["ast_symbol_context_tokens"] for row in rows),
        "avg_doc_ast_context_tokens": _avg_number(row["doc_ast_context_tokens"] for row in rows),
        "code_only_context_token_reduction_vs_full_file": _relative_reduction(
            _avg_number(row["full_file_context_tokens"] for row in rows),
            _avg_number(row["ast_symbol_context_tokens"] for row in rows),
        ),
        "avg_file_level_tool_calls_est": _avg_number(row["file_level_tool_calls_est"] for row in rows),
        "avg_repomap_tool_calls_est": _avg_number(row["repomap_tool_calls_est"] for row in rows),
        "tool_call_reduction_est": _relative_reduction(
            _avg_number(row["file_level_tool_calls_est"] for row in rows),
            _avg_number(row["repomap_tool_calls_est"] for row in rows),
        ),
        "deterministic_patch_pass_rate": _patch_pass_rates(w9_suite),
        "retrieval_comparison_top5": _retrieval_top5(w12),
    }
    return {
        "metric_notes": {
            "target_symbol_hit@k": "Measured on eval-harness coding cases from returned context symbols.",
            "tool_call_reduction_est": "Estimated first-round context acquisition calls: file-level grep/search + file reads vs Repo-Map target read.",
            "context_token_reduction": "Measured on current tiny harness files; not representative of large repositories.",
        },
        "summary": summary,
        "rows": rows,
    }


def write_report(payload: dict, output_json: Path) -> Path:
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    md = output_json.with_suffix(".md")
    s = payload["summary"]
    lines = [
        "# Repo-Map / CodeGraph Metrics",
        "",
        f"- Cases: {s['cases']}",
        f"- Top K: {s['top_k']}",
        "",
        "## Summary",
        "",
        f"- grep target_symbol_hit@{s['top_k']}: {_pct(s['grep_target_symbol_hit@k'])}",
        f"- AST / Repo-Map target_symbol_hit@{s['top_k']}: {_pct(s['ast_target_symbol_hit@k'])}",
        f"- Doc+AST target_symbol_hit@{s['top_k']}: {_pct(s['doc_ast_target_symbol_hit@k'])}",
        f"- Estimated first-round tool calls: {s['avg_file_level_tool_calls_est']:.2f} -> {s['avg_repomap_tool_calls_est']:.2f} ({_pct(s['tool_call_reduction_est'])} reduction)",
        f"- Code-only context tokens: {s['avg_full_file_context_tokens']:.2f} -> {s['avg_ast_symbol_context_tokens']:.2f} ({_pct(s['code_only_context_token_reduction_vs_full_file'])} reduction)",
        "",
        "Note: token reduction is not resume-worthy on the current tiny harness because source files are too small.",
        "",
        "## Patch Pass Rate",
        "",
        "| Mode | Tests Passed | Pass Rate |",
        "|---|---:|---:|",
    ]
    for mode, item in s["deterministic_patch_pass_rate"].items():
        lines.append(f"| {mode} | {item['tests_passed']}/{item['cases']} | {_pct(item['pass_rate'])} |")
    lines.extend(
        [
            "",
            "## Retrieval Top-5",
            "",
            "| Mode | doc_hit@5 | symbol_hit@5 | file_hit@5 | keyword_hit@5 | MRR |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for mode, item in s["retrieval_comparison_top5"].items():
        lines.append(
            f"| {mode} | {_pct(item['doc_hit@5'])} | {_pct(item['symbol_hit@5'])} | {_pct(item['file_hit@5'])} | {_pct(item['keyword_hit@5'])} | {item['mrr']:.3f} |"
        )
    md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return md


def _load_json(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _unique_existing_files(case_dir: Path, context: list[dict]) -> list[str]:
    files = []
    for item in context:
        file_path = item.get("file_path")
        if not file_path or file_path in files:
            continue
        if (case_dir / "repo_before" / file_path).exists():
            files.append(file_path)
    return files


def _symbol_hit(context: list[dict], expected_symbols: set[str]) -> bool:
    if not expected_symbols:
        return False
    returned = {item.get("symbol_name") for item in context if item.get("symbol_name")}
    return bool(returned & expected_symbols)


def _token_count(text: str) -> int:
    return len(str(text).split())


def _avg(values) -> float:
    items = list(values)
    return sum(bool(item) for item in items) / len(items) if items else 0.0


def _avg_number(values) -> float:
    items = [float(item) for item in values]
    return sum(items) / len(items) if items else 0.0


def _relative_reduction(before: float, after: float) -> float:
    if before <= 0:
        return 0.0
    return (before - after) / before


def _patch_pass_rates(suite: dict) -> dict:
    by_mode = ((suite.get("summary") or {}).get("by_mode") or {})
    result = {}
    for mode in ("grep_agent", "ast_rag", "doc_rag_plus_ast", "agentic_rag"):
        row = by_mode.get(mode) or {}
        cases = int(row.get("cases") or 0)
        tests_passed = int(row.get("tests_passed") or 0)
        result[mode] = {
            "cases": cases,
            "tests_passed": tests_passed,
            "pass_rate": tests_passed / cases if cases else 0.0,
        }
    return result


def _retrieval_top5(report: dict) -> dict:
    modes = report.get("modes") or {}
    result = {}
    for mode in ("no_rag", "grep", "hybrid", "codegraph"):
        row = modes.get(mode) or {}
        result[mode] = {
            "doc_hit@5": float(row.get("doc_hit@5") or 0.0),
            "symbol_hit@5": float(row.get("symbol_hit@5") or 0.0),
            "file_hit@5": float(row.get("file_hit@5") or 0.0),
            "keyword_hit@5": float(row.get("keyword_hit@5") or 0.0),
            "mrr": float(row.get("mrr") or 0.0),
        }
    return result


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", default=str(PROJECT_ROOT / "eval-harness" / "cases"))
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--output", default=str(PROJECT_ROOT / "reports" / "W15_REPOMAP_CODEGRAPH_METRICS.json"))
    args = parser.parse_args()
    payload = evaluate(Path(args.cases), top_k=args.top_k)
    output_md = write_report(payload, Path(args.output))
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    print(f"\nReport written: {output_md}")


if __name__ == "__main__":
    main()
