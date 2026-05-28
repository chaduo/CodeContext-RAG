from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import SOURCES_CONFIG
from app.ingest.repo_indexer import ingest_repo_symbols


if __name__ == "__main__":
    print(json.dumps(ingest_repo_symbols(SOURCES_CONFIG), ensure_ascii=False, indent=2))

