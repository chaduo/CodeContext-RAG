from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal


AssetType = Literal[
    "paper",
    "paper_note",
    "readme",
    "experiment",
    "issue",
    "meeting_note",
    "code_symbol",
    "codegraph_trace",
    "harness_report",
    "runbook",
]


@dataclass
class Evidence:
    source_type: str
    source_path: str
    quote: str | None = None
    line_start: int | None = None
    line_end: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class KnowledgeAsset:
    asset_id: str
    project_id: str
    kb_id: str
    asset_type: AssetType
    title: str
    content: str
    source_path: str
    source_type: str
    doc_version: str
    content_hash: str
    status: Literal["active", "archived"] = "active"
    file_path: str | None = None
    symbol_name: str | None = None
    symbol_type: str | None = None
    start_line: int | None = None
    end_line: int | None = None
    commit_hash: str | None = None
    related_files: list[str] = field(default_factory=list)
    related_symbols: list[str] = field(default_factory=list)
    related_tests: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    evidence: list[Evidence] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)

    def metadata(self) -> dict[str, Any]:
        return {
            "related_files": self.related_files,
            "related_symbols": self.related_symbols,
            "related_tests": self.related_tests,
            "tags": self.tags,
            "evidence": [item.to_dict() for item in self.evidence],
            "extra": self.extra,
        }

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["evidence"] = [item.to_dict() for item in self.evidence]
        return data


def asset_from_row(row: dict[str, Any]) -> KnowledgeAsset:
    import json

    metadata = json.loads(row.get("metadata_json") or "{}")
    return KnowledgeAsset(
        asset_id=row["asset_id"],
        project_id=row["project_id"],
        kb_id=row["kb_id"],
        asset_type=row["asset_type"],
        title=row["title"],
        content=row["content"],
        source_path=row["source_path"],
        source_type=row["source_type"],
        doc_version=row["doc_version"],
        content_hash=row["content_hash"],
        status=row["status"],
        file_path=row.get("file_path"),
        symbol_name=row.get("symbol_name"),
        symbol_type=row.get("symbol_type"),
        start_line=row.get("start_line"),
        end_line=row.get("end_line"),
        commit_hash=row.get("commit_hash"),
        related_files=list(metadata.get("related_files", [])),
        related_symbols=list(metadata.get("related_symbols", [])),
        related_tests=list(metadata.get("related_tests", [])),
        tags=list(metadata.get("tags", [])),
        evidence=[Evidence(**item) for item in metadata.get("evidence", [])],
        extra=dict(metadata.get("extra", {})),
    )
