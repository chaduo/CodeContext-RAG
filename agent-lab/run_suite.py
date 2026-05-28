from __future__ import annotations

import argparse
import json
from pathlib import Path

from run_agent_task import ROOT, run_case


MODES = [
    "no_rag",
    "grep_agent",
    "token_rag",
    "ast_rag",
    "doc_rag",
    "doc_rag_plus_ast",
    "agentic_rag",
]


def summarize(results: list[dict]) -> dict:
    total = len(results)
    generated = [r for r in results if r["patch_generated"]]
    guard_blocked = [r for r in results if r["patch_generated"] and not r["guard_ok"]]
    applied = [r for r in results if r["patch_generated"] and r["guard_ok"]]
    passed = [r for r in results if r["tests_ok"]]

    by_mode = {}
    for mode in MODES:
        rows = [r for r in results if r["mode"] == mode]
        by_mode[mode] = {
            "cases": len(rows),
            "patch_generated": sum(1 for r in rows if r["patch_generated"]),
            "guard_blocked": sum(1 for r in rows if r["patch_generated"] and not r["guard_ok"]),
            "tests_passed": sum(1 for r in rows if r["tests_ok"]),
        }

    return {
        "total_runs": total,
        "patch_generated": f"{len(generated)}/{total}",
        "patch_apply_rate": f"{len(applied)}/{len(generated)}" if generated else "0/0",
        "test_pass_rate": f"{len(passed)}/{total}",
        "bad_patch_block_rate": f"{len(guard_blocked)}/{len(guard_blocked)}" if guard_blocked else "0/0",
        "by_mode": by_mode,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases-dir", default="eval-harness/cases")
    parser.add_argument("--output", default="")
    args = parser.parse_args()

    cases_dir = ROOT / args.cases_dir
    case_dirs = sorted(path for path in cases_dir.iterdir() if path.is_dir())

    results = []
    for case_dir in case_dirs:
        for mode in MODES:
            results.append(run_case(case_dir, mode))

    payload = {
        "cases": [case.name for case in case_dirs],
        "modes": MODES,
        "summary": summarize(results),
        "results": results,
    }

    text = json.dumps(payload, ensure_ascii=False, indent=2)
    print(text)
    if args.output:
        output = ROOT / args.output
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
