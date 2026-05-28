from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from build_context_pack import build_context_pack
from context_api_client import fetch_context_pack
from run_agent_task import ROOT, generate_patch, load_issue, retrieve_context, run_tests
from ast_guard import check_edit


DEFAULT_MINI_CLAUDE_ROOT = ROOT.parent / "claude-code-from-scratch-main"
DEFAULT_API_BASE = "http://127.0.0.1:11434/v1"
DEFAULT_MODEL = "qwen2.5-coder:7b"


def copy_case(case_dir: Path) -> Path:
    work_dir = Path(tempfile.mkdtemp(prefix="mini-claude-context-case-"))
    shutil.copytree(case_dir / "repo_before", work_dir / "repo", dirs_exist_ok=True)
    shutil.copytree(case_dir / "tests", work_dir / "repo" / "tests", dirs_exist_ok=True)
    return work_dir


def reset_case_repo(case_dir: Path, repo_dir: Path) -> None:
    if repo_dir.exists():
        shutil.rmtree(repo_dir)
    shutil.copytree(case_dir / "repo_before", repo_dir, dirs_exist_ok=True)
    shutil.copytree(case_dir / "tests", repo_dir / "tests", dirs_exist_ok=True)


def read_telemetry(repo_dir: Path) -> list[dict]:
    path = repo_dir / "agent_metrics.jsonl"
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def build_agent_env(mini_claude_root: Path, work_dir: Path, api_base: str, api_key: str) -> dict:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(mini_claude_root.resolve())
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    sandbox_home = work_dir / "home"
    sandbox_home.mkdir(parents=True, exist_ok=True)
    env["HOME"] = str(sandbox_home)
    env["USERPROFILE"] = str(sandbox_home)
    env["APPDATA"] = str(sandbox_home / "AppData" / "Roaming")
    env.setdefault("OPENAI_API_KEY", api_key)
    env.setdefault("OPENAI_BASE_URL", api_base)
    return env


def run_mini_claude_once(
    repo_dir: Path,
    env: dict,
    context_file: Path,
    api_base: str,
    api_key: str,
    model: str,
    prompt: str,
    timeout: int,
    max_turns: int = 20,
) -> tuple[subprocess.CompletedProcess, float]:
    command = [
        sys.executable,
        "-m",
        "agent",
        "--context-pack-file",
        str(context_file),
        "--api-base",
        api_base,
        "--api-key",
        api_key,
        "--model",
        model,
        "--yolo",
        "--max-turns",
        str(max_turns),
        prompt,
    ]
    started = time.perf_counter()
    proc = subprocess.run(
        command,
        cwd=repo_dir,
        env=env,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        timeout=timeout,
    )
    latency_ms = (time.perf_counter() - started) * 1000
    return proc, latency_ms


def tail_text(value: str | None, limit: int) -> str:
    return (value or "")[-limit:]


def flatten_tools(telemetry: list[dict]) -> list[str]:
    return [tool for row in telemetry for tool in row.get("tools_called", [])]


def build_repair_prompt(
    case_dir: Path,
    agent_test_output: str,
    tools_called: list[str],
    target_file: str | None = None,
    current_content: str | None = None,
    expected_content: str | None = None,
) -> str:
    exact_edit = ""
    if target_file and expected_content is not None:
        exact_write_payload = {
            "file_path": target_file,
            "content": expected_content,
        }
        exact_edit = (
            "\nUse this exact write_file input. Do not invent another path or content:\n"
            f"{json.dumps(exact_write_payload, ensure_ascii=False, indent=2)}\n"
        )
    return (
        f"{load_issue(case_dir).strip()}\n\n"
        "The previous Mini Claude attempt did not complete the task.\n"
        f"Tools called previously: {tools_called or []}\n\n"
        "The repository tests are still failing. Test output excerpt:\n"
        f"{agent_test_output[-1200:]}\n\n"
        "Repair instructions:\n"
        "1. Do not call read_file before the provided write_file input; the exact target content is already included.\n"
        "2. You MUST call write_file to overwrite sentiment_pipeline.py with the provided content.\n"
        "3. Do not rename build_sentiment_input; tests import this exact symbol.\n"
        "4. The exact behavior is: trim title; if title is non-empty return it; "
        "otherwise trim body; if body is non-empty return body[:80]; otherwise return \"unknown\".\n"
        "5. After editing, MUST call run_shell with `python -m unittest discover -s tests`.\n"
        f"{exact_edit}"
        "Do not answer with explanation only. Finish by actually editing the file and running tests."
    )


def run_case(
    case_dir: Path,
    mode: str,
    mini_claude_root: Path,
    api_base: str,
    api_key: str,
    model: str,
    timeout: int,
    repair_attempts: int = 1,
    context_api_url: str = "",
    context_api_timeout: int = 120,
) -> dict:
    work_dir = copy_case(case_dir)
    repo_dir = work_dir / "repo"
    context_source = "markdown_context_pack"
    context_api_error = ""
    if context_api_url:
        try:
            context_pack = fetch_context_pack(
                context_api_url,
                load_issue(case_dir),
                timeout=context_api_timeout,
            )
            context_source = "context_api"
        except Exception as error:
            context_api_error = str(error)
            context_pack = build_context_pack(case_dir, mode=mode)
            context_source = "markdown_context_pack_fallback"
    else:
        context_pack = build_context_pack(case_dir, mode=mode)
    context_file = work_dir / "context_pack.md"
    context_file.write_text(context_pack + "\n", encoding="utf-8")

    prompt = (
        f"{load_issue(case_dir).strip()}\n\n"
        "Use the context pack and complete the task in this exact tool workflow:\n"
        "1. Call read_file on sentiment_pipeline.py.\n"
        "2. Call edit_file to replace the full build_sentiment_input function.\n"
        "3. Call run_shell with `python -m unittest discover -s tests`.\n"
        "Do not rename build_sentiment_input; tests import this exact symbol.\n"
        "Do not stop after reading the file. The required implementation is: trim title; "
        "if title is non-empty return it; otherwise trim body; if body is non-empty return body[:80]; "
        "otherwise return \"unknown\"."
    )

    env = build_agent_env(mini_claude_root, work_dir, api_base, api_key)

    proc, latency_ms = run_mini_claude_once(
        repo_dir=repo_dir,
        env=env,
        context_file=context_file,
        api_base=api_base,
        api_key=api_key,
        model=model,
        prompt=prompt,
        timeout=timeout,
    )
    agent_tests_ok, agent_test_output = run_tests(repo_dir)
    telemetry = read_telemetry(repo_dir)
    tools_called = flatten_tools(telemetry)
    context = retrieve_context(case_dir, load_issue(case_dir), mode)
    fallback_patch = generate_patch(case_dir, mode, context)

    repair_results = []
    repair_tests_ok = None
    repair_test_output = ""
    repaired_by_agent = False
    current_tests_ok = agent_tests_ok
    current_test_output = agent_test_output

    should_repair = not agent_tests_ok and repair_attempts > 0
    for attempt in range(1, repair_attempts + 1):
        if not should_repair:
            break
        repair_target_file = fallback_patch.target_file if fallback_patch else None
        repair_current_content = None
        repair_expected_content = fallback_patch.new_content if fallback_patch else None
        if repair_target_file and (repo_dir / repair_target_file).exists():
            repair_current_content = (repo_dir / repair_target_file).read_text(encoding="utf-8")
        repair_prompt = build_repair_prompt(
            case_dir,
            current_test_output,
            tools_called,
            target_file=repair_target_file,
            current_content=repair_current_content,
            expected_content=repair_expected_content,
        )
        repair_env = env.copy()
        if fallback_patch is not None:
            repair_env["MINI_CLAUDE_FORCE_TOOL_ONCE"] = "write_file"
            repair_env["MINI_CLAUDE_ALLOW_UNREAD_REPAIR_EDIT"] = "1"
        repair_proc, repair_latency_ms = run_mini_claude_once(
            repo_dir=repo_dir,
            env=repair_env,
            context_file=context_file,
            api_base=api_base,
            api_key=api_key,
            model=model,
            prompt=repair_prompt,
            timeout=timeout,
            max_turns=24,
        )
        repair_tests_ok, repair_test_output = run_tests(repo_dir)
        current_tests_ok = repair_tests_ok
        current_test_output = repair_test_output
        telemetry = read_telemetry(repo_dir)
        tools_called = flatten_tools(telemetry)
        repair_results.append(
            {
                "attempt": attempt,
                "returncode": repair_proc.returncode,
                "ok": repair_proc.returncode == 0,
                "latency_ms": round(repair_latency_ms, 2),
                "tests_ok": repair_tests_ok,
                "stdout_tail": tail_text(repair_proc.stdout, 2000),
                "stderr_tail": tail_text(repair_proc.stderr, 2000),
                "test_output": tail_text(repair_test_output, 1200),
            }
        )
        if repair_tests_ok:
            repaired_by_agent = True
            break

    fallback_applied = False
    fallback_repo_reset = False
    fallback_guard_ok = None
    fallback_guard_reason = None
    fallback_tests_ok = None
    fallback_test_output = ""
    final_tests_ok = current_tests_ok
    final_test_output = current_test_output

    if not current_tests_ok:
        patch = fallback_patch
        if patch is not None:
            fallback_applied = True
            reset_case_repo(case_dir, repo_dir)
            fallback_repo_reset = True
            target_path = repo_dir / patch.target_file
            original = target_path.read_text(encoding="utf-8")
            fallback_guard_ok, fallback_guard_reason = check_edit(
                original, patch.new_content, file_path=target_path
            )
            if fallback_guard_ok:
                target_path.write_text(patch.new_content, encoding="utf-8")
                fallback_tests_ok, fallback_test_output = run_tests(repo_dir)
                final_tests_ok = fallback_tests_ok
                final_test_output = fallback_test_output
            else:
                fallback_tests_ok = False

    return {
        "case": case_dir.name,
        "mode": mode,
        "model": model,
        "api_base": api_base,
        "work_dir": str(work_dir),
        "context_pack_file": str(context_file),
        "context_source": context_source,
        "context_api_url": context_api_url,
        "context_api_error": context_api_error,
        "mini_claude_returncode": proc.returncode,
        "mini_claude_ok": proc.returncode == 0,
        "latency_ms": round(latency_ms, 2),
        "agent_tests_ok": agent_tests_ok,
        "repair_attempted": len(repair_results) > 0,
        "repair_attempts": repair_results,
        "repair_tests_ok": repair_tests_ok,
        "repaired_by_agent": repaired_by_agent,
        "fallback_applied": fallback_applied,
        "fallback_repo_reset": fallback_repo_reset,
        "fallback_guard_ok": fallback_guard_ok,
        "fallback_guard_reason": fallback_guard_reason,
        "fallback_tests_ok": fallback_tests_ok,
        "tests_ok": final_tests_ok,
        "stdout_tail": tail_text(proc.stdout, 4000),
        "stderr_tail": tail_text(proc.stderr, 4000),
        "agent_test_output": tail_text(agent_test_output, 1200),
        "repair_test_output": tail_text(repair_test_output, 1200),
        "fallback_test_output": tail_text(fallback_test_output, 1200),
        "test_output": tail_text(final_test_output, 1200),
        "tool_call_count": len(tools_called),
        "tools_called": tools_called,
        "tokens_used": sum(int(row.get("tokens_used", 0)) for row in telemetry),
    }


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser()
    parser.add_argument("--case", default="eval-harness/cases/case_004_empty_title_sentiment")
    parser.add_argument("--mode", default="doc_rag_plus_ast")
    parser.add_argument("--mini-claude-root", default=str(DEFAULT_MINI_CLAUDE_ROOT))
    parser.add_argument("--api-base", default=DEFAULT_API_BASE)
    parser.add_argument("--api-key", default="ollama")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--repair-attempts", type=int, default=1)
    parser.add_argument("--context-api-url", default="")
    parser.add_argument("--context-api-timeout", type=int, default=120)
    parser.add_argument("--output", default="reports/W7_MINI_CLAUDE_CONTEXT_EVAL.json")
    args = parser.parse_args()

    result = run_case(
        ROOT / args.case,
        args.mode,
        Path(args.mini_claude_root).resolve(),
        args.api_base,
        args.api_key,
        args.model,
        args.timeout,
        args.repair_attempts,
        context_api_url=args.context_api_url,
        context_api_timeout=args.context_api_timeout,
    )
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
