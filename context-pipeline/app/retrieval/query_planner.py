from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import yaml

from app.config import CONFIG_DIR


DOMAIN_DICTIONARY = CONFIG_DIR / "domain_dictionary.yaml"


@dataclass
class QueryPlan:
    task: str
    project_id: str
    intent: str
    expanded_query: str
    local_queries: list[str] = field(default_factory=list)
    ragflow_queries: list[str] = field(default_factory=list)
    code_queries: list[str] = field(default_factory=list)
    evidence_queries: list[str] = field(default_factory=list)
    candidate_symbols: list[str] = field(default_factory=list)
    candidate_files: list[str] = field(default_factory=list)
    domain_terms: list[str] = field(default_factory=list)
    required_evidence: list[str] = field(default_factory=list)
    preferred_asset_types: list[str] = field(default_factory=list)
    reasoning_steps: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def build_query_plan(
    task: str,
    project_id: str = "news-opinion-analysis",
    dictionary_path: Path = DOMAIN_DICTIONARY,
) -> QueryPlan:
    dictionary = _load_dictionary(dictionary_path)
    matched_terms = _match_domain_terms(task, dictionary)
    explicit_symbols = _extract_symbols(task)
    explicit_files = _extract_files(task)
    domain_symbols = _collect_from_terms(matched_terms, "related_symbols")
    domain_files = _collect_from_terms(matched_terms, "related_files")
    expansions = _collect_from_terms(matched_terms, "expansions")
    intent = _detect_intent(task, dictionary)
    intent_config = dictionary.get("intents", {}).get(intent, {})

    candidate_symbols = _dedupe([*explicit_symbols, *domain_symbols])
    candidate_files = _dedupe([*explicit_files, *domain_files])
    domain_terms = _dedupe([*matched_terms.keys(), *expansions])
    expanded_query = " ".join(
        part
        for part in [
            task.strip(),
            " ".join(domain_terms),
            " ".join(candidate_symbols),
            " ".join(candidate_files),
        ]
        if part
    )

    code_focus = " ".join(_dedupe([*candidate_symbols, *candidate_files]))
    local_queries = _dedupe([task, expanded_query, code_focus])
    ragflow_queries = _dedupe(
        [
            task,
            " ".join(part for part in [task, " ".join(expansions)] if part),
            " ".join(part for part in [task, "historical issue experiment decision"] if part),
        ]
    )
    code_queries = _dedupe([code_focus, " ".join(part for part in [task, code_focus] if part)])
    evidence_queries = _dedupe(
        [
            " ".join(part for part in [task, "issue experiment decision constraints"] if part),
            " ".join(part for part in [task, "pytest failure harness report"] if part),
            " ".join(part for part in [task, "codegraph trace impact"] if part),
        ]
    )

    reasoning_steps = [
        "Identify task intent from bug-fix/code/experiment cues.",
        "Extract explicit symbols and file paths from the user task.",
        "Expand project-specific terms through the domain dictionary.",
        "Build separate local, RAGFlow, code, and evidence-focused queries.",
        "Require code evidence plus historical decision evidence for bug-fix tasks.",
    ]

    return QueryPlan(
        task=task,
        project_id=project_id,
        intent=intent,
        expanded_query=expanded_query.strip() or task,
        local_queries=local_queries or [task],
        ragflow_queries=ragflow_queries or [task],
        code_queries=code_queries or [task],
        evidence_queries=evidence_queries or [task],
        candidate_symbols=candidate_symbols,
        candidate_files=candidate_files,
        domain_terms=domain_terms,
        required_evidence=list(intent_config.get("required_evidence", [])),
        preferred_asset_types=list(intent_config.get("preferred_asset_types", [])),
        reasoning_steps=reasoning_steps,
    )


def _load_dictionary(path: Path) -> dict:
    if not path.exists():
        return {"terms": {}, "intents": {}}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {"terms": {}, "intents": {}}


def _match_domain_terms(task: str, dictionary: dict) -> dict[str, dict]:
    lowered = task.lower()
    matched: dict[str, dict] = {}
    for name, config in dictionary.get("terms", {}).items():
        aliases = [name, *config.get("aliases", [])]
        if any(str(alias).lower() in lowered for alias in aliases):
            matched[name] = config
            continue
        symbol_hits = [item for item in config.get("related_symbols", []) if str(item).lower() in lowered]
        file_hits = [item for item in config.get("related_files", []) if str(item).lower() in lowered]
        if symbol_hits or file_hits:
            matched[name] = config
    return matched


def _detect_intent(task: str, dictionary: dict) -> str:
    lowered = task.lower()
    best_intent = "code_question"
    best_score = -1
    for intent, config in dictionary.get("intents", {}).items():
        score = sum(1 for cue in config.get("cues", []) if str(cue).lower() in lowered)
        if score > best_score:
            best_intent = intent
            best_score = score
    return best_intent


def _collect_from_terms(matched_terms: dict[str, dict], key: str) -> list[str]:
    values: list[str] = []
    for config in matched_terms.values():
        for value in config.get(key, []):
            values.append(str(value))
    return _dedupe(values)


def _extract_symbols(text: str) -> list[str]:
    symbols = re.findall(r"\b[a-zA-Z_][a-zA-Z0-9_]*\b", text)
    return _dedupe(item for item in symbols if "_" in item and not item.endswith("_py"))


def _extract_files(text: str) -> list[str]:
    return _dedupe(re.findall(r"\b[\w./\\-]+\.py\b", text))


def _dedupe(values) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        item = re.sub(r"\s+", " ", str(value)).strip()
        if not item or item in seen:
            continue
        seen.add(item)
        result.append(item)
    return result
