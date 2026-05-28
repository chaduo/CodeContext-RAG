from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class SourceConfig:
    source_id: str
    source_type: str
    path: str
    include: list[str] = field(default_factory=lambda: ["**/*"])
    exclude: list[str] = field(default_factory=list)


@dataclass
class PipelineConfig:
    project_id: str
    kb_id: str
    sources: list[SourceConfig]


def load_sources_config(path: Path) -> PipelineConfig:
    raw: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return PipelineConfig(
        project_id=raw.get("project_id", "news-opinion-analysis"),
        kb_id=raw.get("kb_id", "lab-private-kb"),
        sources=[SourceConfig(**item) for item in raw.get("sources", [])],
    )
