from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


RelationType = Literal[
    "related_to",
    "implements",
    "failed_in",
    "fixed_by",
    "tested_by",
    "calls",
    "imports",
    "mentions",
    "derived_from",
]


@dataclass
class Relation:
    src_asset_id: str
    relation_type: RelationType
    dst_asset_id: str
    evidence_source: str | None = None
