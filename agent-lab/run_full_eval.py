from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def run_step(name: str, command: list[str], timeout: int) -> dict:
    proc = subprocess.run(
        command,
        cwd=ROOT,
        text=True,
        capture_output=True,
        timeout=timeout,
    )
    return {
        "name": name,
        "command": command,
        "returncode": proc.returncode,
        "ok": proc.returncode == 0,
        "stdout_tail": proc.stdout[-3000:],
        "stderr_tail": proc.stderr[-3000:],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--api-base", default="http://127.0.0.1:11434/v1")
    parser.add_argument("--ollama-base-url", default="http://127.0.0.1:11434")
    parser.add_argument("--api-key", default="ollama")
    parser.add_argument("--model", default="qwen2.5-coder:7b")
    parser.add_argument("--case", default="eval-harness/cases/case_004_empty_title_sentiment")
    parser.add_argument("--mode", default="doc_rag_plus_ast")
    parser.add_argument("--mini-claude-python", default=sys.executable)
    parser.add_argument("--context-api-url", default="")
    parser.add_argument("--skip-real-agent", action="store_true")
    parser.add_argument("--output", default="reports/W7_FULL_EVAL.json")
    args = parser.parse_args()

    steps = [
        (
            "deterministic_suite",
            [sys.executable, "agent-lab/run_suite.py", "--output", "reports/W5_SUITE_RESULT.json"],
            120,
        ),
        (
            "context_metrics",
            [sys.executable, "agent-lab/eval_context_pack.py", "--output", "reports/W6_CONTEXT_METRICS.json"],
            120,
        ),
    ]

    if not args.skip_real_agent:
        steps.extend(
            [
                (
                    "openai_compatible_direct",
                    [
                        sys.executable,
                        "agent-lab/run_openai_context_eval.py",
                        "--case",
                        args.case,
                        "--mode",
                        args.mode,
                        "--api-base",
                        args.api_base,
                        "--api-key",
                        args.api_key,
                        "--model",
                        args.model,
                        "--timeout",
                        "60",
                        "--output",
                        "reports/W7_OPENAI_CONTEXT_EVAL.json",
                    ],
                    90,
                ),
                (
                    "ollama_native_direct",
                    [
                        sys.executable,
                        "agent-lab/run_ollama_context_eval.py",
                        "--case",
                        args.case,
                        "--mode",
                        args.mode,
                        "--base-url",
                        args.ollama_base_url,
                        "--model",
                        args.model,
                        "--timeout",
                        "60",
                        "--output",
                        "reports/W7_OLLAMA_CONTEXT_EVAL.json",
                    ],
                    90,
                ),
                (
                    "mini_claude_context_eval",
                    [
                        args.mini_claude_python,
                        "agent-lab/run_mini_claude_context_eval.py",
                        "--case",
                        args.case,
                        "--mode",
                        args.mode,
                        "--api-base",
                        args.api_base,
                        "--api-key",
                        args.api_key,
                        "--model",
                        args.model,
                        "--timeout",
                        "180",
                        "--output",
                        "reports/W7_MINI_CLAUDE_CONTEXT_EVAL.json",
                    ]
                    + (
                        ["--context-api-url", args.context_api_url]
                        if args.context_api_url
                        else []
                    ),
                    240,
                ),
            ]
        )

    results = []
    for name, command, timeout in steps:
        results.append(run_step(name, command, timeout))

    payload = {
        "ok": all(step["ok"] for step in results),
        "steps": results,
    }
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    print(text)
    output = ROOT / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(text + "\n", encoding="utf-8")
    if not payload["ok"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
