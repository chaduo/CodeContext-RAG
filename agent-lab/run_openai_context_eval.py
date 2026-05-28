from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from build_context_pack import build_context_pack
from run_agent_task import ROOT, load_issue, run_tests
from ast_guard import check_edit


DEFAULT_API_BASE = "http://127.0.0.1:11434/v1"
DEFAULT_MODEL = "qwen2.5-coder:7b"


def call_chat_completions(api_base: str, api_key: str, model: str, prompt: str, timeout: int) -> tuple[str, float]:
    payload = {
        "model": model,
        "stream": False,
        "temperature": 0,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are a local coding agent. Return only valid JSON with keys "
                    "target_file and new_content. The new_content value must be the full replacement file content."
                ),
            },
            {"role": "user", "content": prompt},
        ],
    }
    req = urllib.request.Request(
        api_base.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    started = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    latency_ms = (time.perf_counter() - started) * 1000
    return body.get("choices", [{}])[0].get("message", {}).get("content", ""), latency_ms


def parse_patch(text: str) -> tuple[str | None, str | None, str | None]:
    raw = text.strip()
    if raw.startswith("```"):
        raw = raw.strip("`")
        if raw.lower().startswith("json"):
            raw = raw[4:].strip()
    start = raw.find("{")
    end = raw.rfind("}")
    if start >= 0 and end >= start:
        raw = raw[start : end + 1]
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as error:
        return None, None, f"invalid json: {error}"
    target_file = payload.get("target_file")
    new_content = payload.get("new_content")
    if not isinstance(target_file, str) or not isinstance(new_content, str):
        return None, None, "missing target_file or new_content"
    return target_file, new_content, None


def copy_case(case_dir: Path) -> Path:
    work_dir = Path(tempfile.mkdtemp(prefix="openai-context-case-"))
    shutil.copytree(case_dir / "repo_before", work_dir / "repo", dirs_exist_ok=True)
    shutil.copytree(case_dir / "tests", work_dir / "repo" / "tests", dirs_exist_ok=True)
    return work_dir


def run_case(case_dir: Path, mode: str, api_base: str, api_key: str, model: str, timeout: int) -> dict:
    context_pack = build_context_pack(case_dir, mode=mode)
    issue = load_issue(case_dir)
    work_dir = copy_case(case_dir)
    repo_dir = work_dir / "repo"
    prompt = (
        f"{context_pack}\n\n"
        "## Repository Root\n\n"
        f"{repo_dir}\n\n"
        "## Task\n\n"
        f"{issue.strip()}\n\n"
        "Return the full replacement content for exactly one target Python file."
    )

    try:
        model_text, latency_ms = call_chat_completions(api_base, api_key, model, prompt, timeout)
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        return {
            "case": case_dir.name,
            "mode": mode,
            "model": model,
            "api_base": api_base,
            "work_dir": str(work_dir),
            "model_ok": False,
            "error": str(error),
            "tests_ok": False,
        }

    target_file, new_content, parse_error = parse_patch(model_text)
    if parse_error:
        return {
            "case": case_dir.name,
            "mode": mode,
            "model": model,
            "api_base": api_base,
            "work_dir": str(work_dir),
            "model_ok": True,
            "latency_ms": round(latency_ms, 2),
            "parse_ok": False,
            "parse_error": parse_error,
            "raw_output": model_text[-2000:],
            "tests_ok": False,
        }

    target_path = repo_dir / target_file
    if not target_path.exists():
        return {
            "case": case_dir.name,
            "mode": mode,
            "model": model,
            "api_base": api_base,
            "work_dir": str(work_dir),
            "model_ok": True,
            "parse_ok": True,
            "guard_ok": False,
            "guard_reason": f"target file not found: {target_file}",
            "raw_output": model_text[-2000:],
            "tests_ok": False,
        }

    original = target_path.read_text(encoding="utf-8")
    guard_ok, guard_reason = check_edit(original, new_content, file_path=target_path)
    if guard_ok:
        target_path.write_text(new_content, encoding="utf-8")
        tests_ok, test_output = run_tests(repo_dir)
    else:
        tests_ok, test_output = False, ""

    return {
        "case": case_dir.name,
        "mode": mode,
        "model": model,
        "api_base": api_base,
        "work_dir": str(work_dir),
        "model_ok": True,
        "latency_ms": round(latency_ms, 2),
        "parse_ok": True,
        "target_file": target_file,
        "guard_ok": guard_ok,
        "guard_reason": guard_reason,
        "tests_ok": tests_ok,
        "test_output": test_output[-1200:],
        "raw_output": model_text[-2000:],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", default="eval-harness/cases/case_004_empty_title_sentiment")
    parser.add_argument("--mode", default="doc_rag_plus_ast")
    parser.add_argument("--api-base", default=DEFAULT_API_BASE)
    parser.add_argument("--api-key", default="ollama")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--output", default="reports/W7_OPENAI_CONTEXT_EVAL.json")
    args = parser.parse_args()

    result = run_case(ROOT / args.case, args.mode, args.api_base, args.api_key, args.model, args.timeout)
    text = json.dumps(result, ensure_ascii=False, indent=2)
    print(text)
    if args.output:
        output = ROOT / args.output
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text + "\n", encoding="utf-8")
    if not result.get("tests_ok"):
        sys.exit(1)


if __name__ == "__main__":
    main()
