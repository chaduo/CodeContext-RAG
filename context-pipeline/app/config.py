from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = ROOT / "configs"
SOURCES_CONFIG = CONFIG_DIR / "sources.yaml"
RAGFLOW_CONFIG = CONFIG_DIR / "ragflow.yaml"

