from __future__ import annotations

import json
import urllib.error
import urllib.request


def fetch_context_pack(
    api_url: str,
    task: str,
    project_id: str = "news-opinion-analysis",
    budget_tokens: int = 4000,
    timeout: int = 120,
) -> str:
    payload = {
        "task": task,
        "project_id": project_id,
        "budget_tokens": budget_tokens,
    }
    request = urllib.request.Request(
        api_url.rstrip("/") + "/context",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            context = json.loads(response.read().decode("utf-8"))
    except urllib.error.URLError as error:
        raise RuntimeError(f"context API request failed: {error}") from error
    return format_context_pack(task, context, api_url)


def format_context_pack(task: str, context: dict, api_url: str) -> str:
    sections = [
        "# Agent Context Pack",
        "",
        f"Source: Project Context Asset API ({api_url.rstrip('/')}/context)",
        "",
        "## Task",
        "",
        task.strip(),
        "",
        "## Action Summary",
        "",
        _format_action_summary(context),
        "",
        "## Query Plan",
        "",
        _format_query_plan(context.get("query_plan", {})),
        "",
        "## Evidence Gate",
        "",
        _format_evidence_gate(context.get("evidence_gate", {})),
        "",
        "## Related Issues",
        "",
        _format_items(context.get("related_issues", [])),
        "",
        "## Related Experiments",
        "",
        _format_items(context.get("related_experiments", [])),
        "",
        "## Related Code Symbols",
        "",
        _format_items(context.get("related_symbols", [])),
        "",
        "## Related Harness Reports",
        "",
        _format_items(context.get("related_harness_reports", [])),
        "",
        "## RAGFlow Evidence",
        "",
        _format_items(context.get("ragflow_evidence", [])),
        "",
        "## Graph Context",
        "",
        _format_graph_context(context.get("graph_context", [])),
        "",
        "## CodeGraph Assets",
        "",
        _format_items(context.get("codegraph_assets", [])),
        "",
        "## Open Source CodeGraph Context",
        "",
        _format_codegraph_context(context.get("codegraph_context", {})),
        "",
        "## Related Tests",
        "",
        _format_list(context.get("related_tests", [])),
        "",
        "## Constraints",
        "",
        _format_list(context.get("constraints", [])),
        "",
        "## Suggested Steps",
        "",
        _format_list(context.get("suggested_steps", [])),
        "",
        "## Retrieval Backends",
        "",
        _format_list(context.get("retrieval_backends", [])),
        "",
        "## Retrieval Errors",
        "",
        _format_errors(context.get("retrieval_errors", [])),
        "",
        "## Working Rules",
        "",
        "- Treat issue/experiment/harness evidence as constraints.",
        "- Before editing a function, check Graph Context for historical decisions linked to that symbol.",
        "- Prefer related code symbols for the first files to inspect.",
        "- Use read_file before edit_file or write_file.",
        "- Run the relevant tests after editing.",
        "",
        "## Available Context API Tools",
        "",
        f"- POST {api_url.rstrip('/')}/tools/search_historical_decisions with target_function.",
        f"- POST {api_url.rstrip('/')}/tools/get_experiment_logs_for_module with module_name.",
        f"- POST {api_url.rstrip('/')}/graph/trace with target.",
        f"- POST {api_url.rstrip('/')}/codegraph/trace with target when open-source codegraph CLI is installed.",
    ]
    return "\n".join(sections).rstrip() + "\n"


def _format_items(items: list[dict]) -> str:
    if not items:
        return "(none)"
    parts = []
    for index, item in enumerate(items, start=1):
        metadata = item.get("metadata") or {}
        header = (
            f"### {index}. {item.get('title', '(untitled)')}\n"
            f"- asset_id: {item.get('asset_id')}\n"
            f"- asset_type: {item.get('asset_type')}\n"
            f"- source_path: {item.get('source_path')}\n"
            f"- score: {item.get('score')}"
        )
        related_symbols = metadata.get("related_symbols") or []
        related_tests = metadata.get("related_tests") or []
        if related_symbols:
            header += "\n- related_symbols: " + ", ".join(related_symbols)
        if related_tests:
            header += "\n- related_tests: " + ", ".join(related_tests)
        content = (item.get("content") or "").strip()
        if len(content) > 1200:
            content = content[:1200].rstrip() + "\n..."
        parts.append(f"{header}\n\n```text\n{content}\n```")
    return "\n\n".join(parts)


def _format_action_summary(context: dict) -> str:
    plan = context.get("query_plan") or {}
    candidate_files = plan.get("candidate_files") or []
    candidate_symbols = plan.get("candidate_symbols") or []
    constraints = context.get("constraints") or []
    related_tests = context.get("related_tests") or []

    if not candidate_files or not candidate_symbols:
        for item in context.get("related_symbols", []):
            metadata = item.get("metadata") or {}
            if not candidate_files and metadata.get("file_path"):
                candidate_files.append(metadata["file_path"])
            if not candidate_symbols and metadata.get("symbol_name"):
                candidate_symbols.append(metadata["symbol_name"])

    lines = [
        "- First inspect and edit the target code symbol before reading unrelated docs.",
        "- Do not stop after reading files; make the edit and run tests.",
    ]
    if candidate_files:
        lines.append(f"- Target file: {candidate_files[0]}")
    if candidate_symbols:
        lines.append(f"- Target symbol: {candidate_symbols[0]}")
    if related_tests:
        lines.append(f"- Test command: python -m unittest discover -s tests")
        lines.append(f"- Related tests: {', '.join(str(item) for item in related_tests[:5])}")
    if constraints:
        lines.append("- Must preserve these constraints:")
        for constraint in constraints[:5]:
            lines.append(f"  - {constraint}")
    return "\n".join(lines)


def _format_query_plan(plan: dict) -> str:
    if not plan:
        return "(none)"
    keys = [
        "intent",
        "expanded_query",
        "candidate_symbols",
        "candidate_files",
        "domain_terms",
        "required_evidence",
        "preferred_asset_types",
    ]
    lines = []
    for key in keys:
        value = plan.get(key)
        if value:
            if isinstance(value, list):
                value = ", ".join(str(item) for item in value)
            lines.append(f"- {key}: {value}")
    return "\n".join(lines) if lines else "(none)"


def _format_evidence_gate(gate: dict) -> str:
    if not gate:
        return "(none)"
    lines = [
        f"- evidence_sufficient: {gate.get('evidence_sufficient')}",
        f"- doc_evidence_present: {gate.get('doc_evidence_present')}",
        f"- code_evidence_present: {gate.get('code_evidence_present')}",
        f"- symbol_recall: {gate.get('symbol_recall')}",
        f"- file_recall: {gate.get('file_recall')}",
        f"- domain_term_recall: {gate.get('domain_term_recall')}",
    ]
    retry_actions = gate.get("retry_actions") or []
    unsupported = gate.get("unsupported_claims") or []
    if retry_actions:
        lines.append("- retry_actions:")
        lines.extend(f"  - {item}" for item in retry_actions)
    if unsupported:
        lines.append("- unsupported_claims:")
        lines.extend(f"  - {item}" for item in unsupported)
    return "\n".join(lines)


def _format_list(items: list) -> str:
    if not items:
        return "(none)"
    return "\n".join(f"- {item}" for item in items)


def _format_errors(items: list[dict]) -> str:
    if not items:
        return "(none)"
    return "\n".join(f"- {item.get('backend')}: {item.get('error')}" for item in items)


def _format_graph_context(items: list[dict]) -> str:
    if not items:
        return "(none)"
    sections = []
    for item in items:
        target = item.get("target", "(unknown)")
        decisions = item.get("historical_decisions", [])
        callers = item.get("callers", [])
        callees = item.get("callees", [])
        lines = [f"### {target}"]
        if decisions:
            lines.append("")
            lines.append("Historical decisions:")
            for decision in decisions[:5]:
                lines.append(
                    f"- {decision.get('asset_type')}: {decision.get('title')} "
                    f"({decision.get('source_path')})"
                )
        if callers:
            lines.append("")
            lines.append("Callers:")
            for caller in callers[:5]:
                lines.append(f"- {caller.get('title') or caller.get('symbol_name')}")
        if callees:
            lines.append("")
            lines.append("Callees/imports:")
            for callee in callees[:5]:
                lines.append(f"- {callee.get('title') or callee.get('symbol_name')}")
        sections.append("\n".join(lines))
    return "\n\n".join(sections)


def _format_codegraph_context(item: dict) -> str:
    if not item:
        return "(not available; install codegraph CLI to enable this section)"
    context = item.get("context") or {}
    trace = item.get("trace") or {}
    if not context.get("available") and not trace.get("available"):
        return "(not available; install codegraph CLI to enable this section)"
    lines = [f"- backend: {item.get('backend', 'colbymchenry/codegraph')}"]
    if context:
        lines.append(f"- context_ok: {context.get('ok')}")
        if context.get("data") is not None:
            lines.append("```json")
            lines.append(json.dumps(context["data"], ensure_ascii=False, indent=2)[:1600])
            lines.append("```")
    if trace:
        lines.append(f"- trace_ok: {trace.get('ok')}")
        for key in ("query", "callers", "callees", "impact"):
            value = trace.get(key) or {}
            if value.get("ok") and value.get("data") is not None:
                lines.append(f"{key}:")
                lines.append("```json")
                lines.append(json.dumps(value["data"], ensure_ascii=False, indent=2)[:1000])
                lines.append("```")
    return "\n".join(lines)
