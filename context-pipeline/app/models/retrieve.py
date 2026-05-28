from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class RetrieveRequest:
    query: str
    project_id: str = "news-opinion-analysis"
    top_k: int = 5
    asset_types: list[str] | None = None


@dataclass
class RetrieveResult:
    asset_id: str
    title: str
    asset_type: str
    content: str
    score: float
    source_path: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class RetrieveResponse:
    results: list[RetrieveResult]
