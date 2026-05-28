from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import SOURCES_CONFIG
from app.graph.relations import link_experience_assets
from app.ingest.harness_reports import ingest_harness_reports
from app.ingest.codegraph_assets import ingest_codegraph_assets
from app.ingest.local_docs import ingest_local_docs
from app.ingest.repo_indexer import ingest_repo_symbols


def main() -> None:
    payload = {
        "local_docs": ingest_local_docs(SOURCES_CONFIG),
        "repo_symbols": ingest_repo_symbols(SOURCES_CONFIG),
        "harness_reports": ingest_harness_reports(SOURCES_CONFIG),
        "experience_code_links": link_experience_assets(),
        "codegraph_assets": ingest_codegraph_assets(),
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
