import json
from collections import defaultdict
from pathlib import Path

from baseline import DATA_DIR, build_chunks, read_documents, retrieve


EVAL_SET = Path(__file__).parent / "eval_set" / "code_queries.json"


def hit_file(results: list[dict], expected_file: str, k: int) -> bool:
    return any(r["file_path"] == expected_file for r in results[:k])


def hit_symbol(results: list[dict], expected_symbols: list[str], k: int) -> bool:
    if not expected_symbols:
        return False
    return any(r.get("symbol_name") in expected_symbols for r in results[:k])


def hit_content_symbol(results: list[dict], expected_symbols: list[str], k: int) -> bool:
    if not expected_symbols:
        return False
    symbol_terms = []
    for symbol in expected_symbols:
        symbol_terms.append(symbol)
        symbol_terms.append(symbol.split(".")[-1])
    return any(
        any(symbol in r.get("content", "") for symbol in symbol_terms)
        for r in results[:k]
    )


def reciprocal_rank_file(results: list[dict], expected_file: str) -> float:
    for idx, result in enumerate(results, start=1):
        if result["file_path"] == expected_file:
            return 1 / idx
    return 0.0


def reciprocal_rank_symbol(results: list[dict], expected_symbols: list[str]) -> float:
    if not expected_symbols:
        return 0.0
    for idx, result in enumerate(results, start=1):
        if result.get("symbol_name") in expected_symbols:
            return 1 / idx
    return 0.0


def symbol_label(result: dict) -> str:
    symbol = result.get("symbol_name")
    if symbol:
        return f"{result['file_path']}::{symbol}"
    return f"{result['file_path']}::tokens({result['start_token']}-{result['end_token']})"


def evaluate(use_ast: bool) -> dict:
    docs = read_documents(DATA_DIR)
    chunks = build_chunks(docs, use_ast=use_ast)
    cases = json.loads(EVAL_SET.read_text(encoding="utf-8"))

    file_hit_at_1 = 0
    file_hit_at_3 = 0
    symbol_hit_at_1 = 0
    symbol_hit_at_3 = 0
    content_hit_at_1 = 0
    content_hit_at_3 = 0
    file_rr_sum = 0.0
    symbol_rr_sum = 0.0
    symbol_cases = 0
    by_type = defaultdict(
        lambda: {
            "cases": 0,
            "symbol_cases": 0,
            "file_hit@1": 0,
            "file_hit@3": 0,
            "content_hit@1": 0,
            "content_hit@3": 0,
            "symbol_hit@1": 0,
            "symbol_hit@3": 0,
            "file_rr_sum": 0.0,
            "symbol_rr_sum": 0.0,
        }
    )

    rows = []
    for case in cases:
        results = retrieve(case["query"], chunks, top_k=5)
        expected_symbols = case.get("expected_symbols", [])
        case_type = case.get("type", "unknown")
        file_hit_1 = hit_file(results, case["expected_file"], 1)
        file_hit_3 = hit_file(results, case["expected_file"], 3)
        content_hit_1 = hit_content_symbol(results, expected_symbols, 1)
        content_hit_3 = hit_content_symbol(results, expected_symbols, 3)
        symbol_hit_1 = hit_symbol(results, expected_symbols, 1)
        symbol_hit_3 = hit_symbol(results, expected_symbols, 3)
        file_rr = reciprocal_rank_file(results, case["expected_file"])
        symbol_rr = reciprocal_rank_symbol(results, expected_symbols)

        file_hit_at_1 += file_hit_1
        file_hit_at_3 += file_hit_3
        file_rr_sum += file_rr

        by_type[case_type]["cases"] += 1
        by_type[case_type]["file_hit@1"] += file_hit_1
        by_type[case_type]["file_hit@3"] += file_hit_3
        by_type[case_type]["file_rr_sum"] += file_rr

        if expected_symbols:
            symbol_cases += 1
            symbol_hit_at_1 += symbol_hit_1
            symbol_hit_at_3 += symbol_hit_3
            content_hit_at_1 += content_hit_1
            content_hit_at_3 += content_hit_3
            symbol_rr_sum += symbol_rr

            by_type[case_type]["symbol_cases"] += 1
            by_type[case_type]["content_hit@1"] += content_hit_1
            by_type[case_type]["content_hit@3"] += content_hit_3
            by_type[case_type]["symbol_hit@1"] += symbol_hit_1
            by_type[case_type]["symbol_hit@3"] += symbol_hit_3
            by_type[case_type]["symbol_rr_sum"] += symbol_rr

        rows.append(
            {
                "id": case.get("id", ""),
                "type": case_type,
                "difficulty": case.get("difficulty", ""),
                "query": case["query"],
                "expected_file": case["expected_file"],
                "expected_symbols": expected_symbols,
                "top1": symbol_label(results[0]) if results else "NO_RESULT",
                "file_hit@1": bool(file_hit_1),
                "symbol_hit@1": bool(symbol_hit_1) if expected_symbols else None,
            }
        )

    total = len(cases)
    by_type_report = {}
    for case_type, stats in sorted(by_type.items()):
        type_cases = stats["cases"]
        type_symbol_cases = stats["symbol_cases"]
        by_type_report[case_type] = {
            "cases": type_cases,
            "symbol_cases": type_symbol_cases,
            "file_hit@1": f"{stats['file_hit@1']}/{type_cases}",
            "file_hit@3": f"{stats['file_hit@3']}/{type_cases}",
            "file_mrr": round(stats["file_rr_sum"] / type_cases, 4) if type_cases else 0,
            "content_hit@1": f"{stats['content_hit@1']}/{type_symbol_cases}" if type_symbol_cases else "N/A",
            "content_hit@3": f"{stats['content_hit@3']}/{type_symbol_cases}" if type_symbol_cases else "N/A",
            "symbol_hit@1": f"{stats['symbol_hit@1']}/{type_symbol_cases}" if type_symbol_cases else "N/A",
            "symbol_hit@3": f"{stats['symbol_hit@3']}/{type_symbol_cases}" if type_symbol_cases else "N/A",
            "symbol_mrr": round(stats["symbol_rr_sum"] / type_symbol_cases, 4) if type_symbol_cases else "N/A",
        }

    return {
        "mode": "ast_metadata" if use_ast else "token_only",
        "docs": len(docs),
        "chunks": len(chunks),
        "cases": total,
        "file_hit@1": f"{file_hit_at_1}/{total}",
        "file_hit@3": f"{file_hit_at_3}/{total}",
        "file_mrr": round(file_rr_sum / total, 4) if total else 0,
        "symbol_hit@1": f"{symbol_hit_at_1}/{symbol_cases}" if symbol_cases else "N/A",
        "symbol_hit@3": f"{symbol_hit_at_3}/{symbol_cases}" if symbol_cases else "N/A",
        "symbol_mrr": round(symbol_rr_sum / symbol_cases, 4) if symbol_cases else "N/A",
        "content_hit@1": f"{content_hit_at_1}/{symbol_cases}" if symbol_cases else "N/A",
        "content_hit@3": f"{content_hit_at_3}/{symbol_cases}" if symbol_cases else "N/A",
        "by_type": by_type_report,
        "rows": rows,
    }


def print_report(report: dict) -> None:
    print("=" * 70)
    print(f"mode: {report['mode']}")
    print(f"docs: {report['docs']}")
    print(f"chunks: {report['chunks']}")
    print(f"cases: {report['cases']}")
    print(f"file_hit@1: {report['file_hit@1']}")
    print(f"file_hit@3: {report['file_hit@3']}")
    print(f"file_mrr: {report['file_mrr']}")
    print(f"content_hit@1: {report['content_hit@1']}")
    print(f"content_hit@3: {report['content_hit@3']}")
    print(f"symbol_hit@1: {report['symbol_hit@1']}")
    print(f"symbol_hit@3: {report['symbol_hit@3']}")
    print(f"symbol_mrr: {report['symbol_mrr']}")
    print()
    print("by_type:")
    for case_type, stats in report["by_type"].items():
        print(
            f"  {case_type}: "
            f"cases={stats['cases']}, "
            f"file_hit@1={stats['file_hit@1']}, "
            f"file_mrr={stats['file_mrr']}, "
            f"symbol_hit@1={stats['symbol_hit@1']}, "
            f"symbol_mrr={stats['symbol_mrr']}"
        )
    print()
    for row in report["rows"]:
        print(f"{row['id']} [{row['type']}/{row['difficulty']}] query: {row['query']}")
        print(f"expected_file: {row['expected_file']}")
        print(f"expected_symbols: {row['expected_symbols']}")
        print(f"top1: {row['top1']}")
        print(f"file_hit@1: {row['file_hit@1']} symbol_hit@1: {row['symbol_hit@1']}")
        print("-" * 70)


def main() -> None:
    print_report(evaluate(use_ast=False))
    print_report(evaluate(use_ast=True))


if __name__ == "__main__":
    main()
