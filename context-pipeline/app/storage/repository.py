from __future__ import annotations

import json
import re
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from sqlite3 import Connection
from collections.abc import Iterator

from app.models.asset import KnowledgeAsset, asset_from_row
from app.models.relation import Relation
from app.storage.db import connect, init_db


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class AssetRepository:
    def __init__(self, db_path: Path | None = None):
        self.db_path = init_db(db_path)

    @contextmanager
    def connection(self) -> Iterator[Connection]:
        conn = connect(self.db_path)
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def upsert_asset(self, asset: KnowledgeAsset) -> bool:
        now = utc_now()
        metadata_json = json.dumps(asset.metadata(), ensure_ascii=False, sort_keys=True)
        with self.connection() as conn:
            row = conn.execute(
                "SELECT content_hash, metadata_json FROM assets WHERE asset_id = ?",
                (asset.asset_id,),
            ).fetchone()
            changed = (
                row is None
                or row["content_hash"] != asset.content_hash
                or (row["metadata_json"] or "{}") != metadata_json
            )
            if row is not None and not changed:
                conn.execute(
                    "UPDATE assets SET status = ?, updated_at = ? WHERE asset_id = ?",
                    (asset.status, now, asset.asset_id),
                )
                return False
            conn.execute(
                """
                INSERT INTO assets (
                  asset_id, project_id, kb_id, asset_type, title, content,
                  source_path, source_type, doc_version, content_hash, status,
                  file_path, symbol_name, symbol_type, start_line, end_line,
                  commit_hash, metadata_json, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(asset_id) DO UPDATE SET
                  project_id=excluded.project_id,
                  kb_id=excluded.kb_id,
                  asset_type=excluded.asset_type,
                  title=excluded.title,
                  content=excluded.content,
                  source_path=excluded.source_path,
                  source_type=excluded.source_type,
                  doc_version=excluded.doc_version,
                  content_hash=excluded.content_hash,
                  status=excluded.status,
                  file_path=excluded.file_path,
                  symbol_name=excluded.symbol_name,
                  symbol_type=excluded.symbol_type,
                  start_line=excluded.start_line,
                  end_line=excluded.end_line,
                  commit_hash=excluded.commit_hash,
                  metadata_json=excluded.metadata_json,
                  updated_at=excluded.updated_at
                """,
                (
                    asset.asset_id,
                    asset.project_id,
                    asset.kb_id,
                    asset.asset_type,
                    asset.title,
                    asset.content,
                    asset.source_path,
                    asset.source_type,
                    asset.doc_version,
                    asset.content_hash,
                    asset.status,
                    asset.file_path,
                    asset.symbol_name,
                    asset.symbol_type,
                    asset.start_line,
                    asset.end_line,
                    asset.commit_hash,
                    metadata_json,
                    now,
                    now,
                ),
            )
        return changed

    def archive_missing_assets(self, source_id: str, seen_asset_ids: set[str]) -> int:
        pattern = f"{source_id}:"
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT asset_id FROM assets WHERE source_type = ? AND status = 'active'",
                (source_id,),
            ).fetchall()
            archive_ids = [row["asset_id"] for row in rows if row["asset_id"] not in seen_asset_ids]
            for asset_id in archive_ids:
                conn.execute(
                    "UPDATE assets SET status = 'archived', updated_at = ? WHERE asset_id = ?",
                    (utc_now(), asset_id),
                )
        return len(archive_ids)

    def list_assets(
        self,
        project_id: str | None = None,
        asset_types: list[str] | None = None,
        status: str = "active",
    ) -> list[KnowledgeAsset]:
        sql = "SELECT * FROM assets WHERE status = ?"
        params: list[object] = [status]
        if project_id:
            sql += " AND project_id = ?"
            params.append(project_id)
        if asset_types:
            sql += " AND asset_type IN (%s)" % ",".join("?" for _ in asset_types)
            params.extend(asset_types)
        sql += " ORDER BY updated_at DESC"
        with self.connection() as conn:
            return [asset_from_row(dict(row)) for row in conn.execute(sql, params).fetchall()]

    def get_asset(self, asset_id: str) -> KnowledgeAsset | None:
        with self.connection() as conn:
            row = conn.execute(
                "SELECT * FROM assets WHERE asset_id = ? AND status = 'active'",
                (asset_id,),
            ).fetchone()
            return asset_from_row(dict(row)) if row else None

    def get_assets_by_ids(self, asset_ids: list[str]) -> list[KnowledgeAsset]:
        if not asset_ids:
            return []
        placeholders = ",".join("?" for _ in asset_ids)
        sql = f"SELECT * FROM assets WHERE status = 'active' AND asset_id IN ({placeholders})"
        with self.connection() as conn:
            rows = conn.execute(sql, asset_ids).fetchall()
        by_id = {row["asset_id"]: asset_from_row(dict(row)) for row in rows}
        return [by_id[asset_id] for asset_id in asset_ids if asset_id in by_id]

    def find_code_symbols(
        self,
        project_id: str,
        symbol_name: str | None = None,
        file_path: str | None = None,
        query: str | None = None,
    ) -> list[KnowledgeAsset]:
        symbols = self.list_assets(project_id=project_id, asset_types=["code_symbol"])
        query_terms = set(_tokens(query or ""))
        result: list[KnowledgeAsset] = []
        for symbol in symbols:
            if symbol_name and symbol.symbol_name != symbol_name:
                continue
            if file_path and symbol.file_path != file_path and symbol.source_path != file_path:
                continue
            if query_terms:
                text = " ".join(
                    [
                        symbol.title,
                        symbol.file_path or "",
                        symbol.symbol_name or "",
                        symbol.symbol_type or "",
                    ]
                )
                symbol_terms = set(_tokens(text))
                if not query_terms & symbol_terms:
                    continue
            result.append(symbol)
        return result

    def search_assets(
        self,
        query: str,
        project_id: str,
        top_k: int = 5,
        asset_types: list[str] | None = None,
    ) -> list[tuple[KnowledgeAsset, float]]:
        query_terms = set(_tokens(query))
        candidates = self.list_assets(project_id=project_id, asset_types=asset_types)
        scored = []
        for asset in candidates:
            text = "\n".join([asset.title, asset.content, asset.source_path, asset.symbol_name or ""])
            terms = _tokens(text)
            if not terms:
                continue
            overlap = sum(1 for term in terms if term in query_terms)
            if overlap == 0:
                continue
            score = overlap / max(len(set(terms)), 1)
            scored.append((asset, score))
        return sorted(scored, key=lambda item: item[1], reverse=True)[:top_k]

    def index_fingerprint(self, project_id: str | None = None) -> dict:
        asset_sql = "SELECT COUNT(*) AS count, MAX(updated_at) AS max_updated_at FROM assets WHERE status = 'active'"
        asset_params: list[object] = []
        if project_id:
            asset_sql += " AND project_id = ?"
            asset_params.append(project_id)
        with self.connection() as conn:
            asset_row = conn.execute(asset_sql, asset_params).fetchone()
            relation_row = conn.execute(
                "SELECT COUNT(*) AS count, MAX(created_at) AS max_created_at FROM relations"
            ).fetchone()
        return {
            "asset_count": int(asset_row["count"] or 0),
            "asset_max_updated_at": asset_row["max_updated_at"] or "",
            "relation_count": int(relation_row["count"] or 0),
            "relation_max_created_at": relation_row["max_created_at"] or "",
        }

    def insert_relation(self, relation: Relation) -> None:
        with self.connection() as conn:
            exists = conn.execute(
                """
                SELECT 1 FROM relations
                WHERE src_asset_id = ? AND relation_type = ? AND dst_asset_id = ?
                  AND COALESCE(evidence_source, '') = COALESCE(?, '')
                LIMIT 1
                """,
                (
                    relation.src_asset_id,
                    relation.relation_type,
                    relation.dst_asset_id,
                    relation.evidence_source,
                ),
            ).fetchone()
            if exists:
                return
            conn.execute(
                """
                INSERT INTO relations(src_asset_id, relation_type, dst_asset_id, evidence_source, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    relation.src_asset_id,
                    relation.relation_type,
                    relation.dst_asset_id,
                    relation.evidence_source,
                    utc_now(),
                ),
            )

    def list_relations(
        self,
        src_asset_id: str | None = None,
        dst_asset_id: str | None = None,
        relation_types: list[str] | None = None,
    ) -> list[Relation]:
        sql = "SELECT src_asset_id, relation_type, dst_asset_id, evidence_source FROM relations WHERE 1 = 1"
        params: list[object] = []
        if src_asset_id:
            sql += " AND src_asset_id = ?"
            params.append(src_asset_id)
        if dst_asset_id:
            sql += " AND dst_asset_id = ?"
            params.append(dst_asset_id)
        if relation_types:
            sql += " AND relation_type IN (%s)" % ",".join("?" for _ in relation_types)
            params.extend(relation_types)
        sql += " ORDER BY id ASC"
        with self.connection() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [
            Relation(
                src_asset_id=row["src_asset_id"],
                relation_type=row["relation_type"],
                dst_asset_id=row["dst_asset_id"],
                evidence_source=row["evidence_source"],
            )
            for row in rows
        ]

    def find_assets_linking_symbol(
        self,
        project_id: str,
        symbol_name: str,
        asset_types: list[str] | None = None,
    ) -> list[KnowledgeAsset]:
        assets = self.list_assets(project_id=project_id, asset_types=asset_types)
        result: list[KnowledgeAsset] = []
        for asset in assets:
            if asset.asset_type == "code_symbol":
                continue
            linked_names = set(asset.related_symbols)
            for linked in asset.extra.get("linked_code_assets", []):
                if linked.get("symbol_name"):
                    linked_names.add(linked["symbol_name"])
            if symbol_name in linked_names:
                result.append(asset)
        return result

    def update_source_state(
        self,
        source_id: str,
        source_type: str,
        source_path: str,
        last_content_hash: str | None = None,
        last_commit_hash: str | None = None,
        status: str = "active",
    ) -> None:
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO source_state(source_id, source_type, source_path, last_sync_at, last_commit_hash, last_content_hash, status)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(source_id) DO UPDATE SET
                  source_type=excluded.source_type,
                  source_path=excluded.source_path,
                  last_sync_at=excluded.last_sync_at,
                  last_commit_hash=excluded.last_commit_hash,
                  last_content_hash=excluded.last_content_hash,
                  status=excluded.status
                """,
                (source_id, source_type, source_path, utc_now(), last_commit_hash, last_content_hash, status),
            )

    def get_ragflow_sync_state(self, asset_id: str, dataset_id: str) -> dict | None:
        with self.connection() as conn:
            row = conn.execute(
                """
                SELECT asset_id, dataset_id, document_ids_json, content_hash, status,
                       last_upload_at, last_parse_at, response_json, error
                FROM ragflow_sync_state
                WHERE asset_id = ? AND dataset_id = ?
                """,
                (asset_id, dataset_id),
            ).fetchone()
        if not row:
            return None
        data = dict(row)
        data["document_ids"] = json.loads(data.pop("document_ids_json") or "[]")
        data["response"] = json.loads(data.pop("response_json") or "{}")
        return data

    def upsert_ragflow_sync_state(
        self,
        asset_id: str,
        dataset_id: str,
        content_hash: str,
        status: str,
        document_ids: list[str] | None = None,
        response: dict | None = None,
        error: str | None = None,
        mark_parsed: bool = False,
    ) -> None:
        now = utc_now()
        document_ids_json = json.dumps(document_ids or [], ensure_ascii=False, sort_keys=True)
        response_json = json.dumps(response or {}, ensure_ascii=False, sort_keys=True)
        with self.connection() as conn:
            current = conn.execute(
                """
                SELECT last_upload_at, last_parse_at
                FROM ragflow_sync_state
                WHERE asset_id = ? AND dataset_id = ?
                """,
                (asset_id, dataset_id),
            ).fetchone()
            last_upload_at = now if status in {"uploaded", "parsed", "failed"} else (
                current["last_upload_at"] if current else None
            )
            last_parse_at = now if mark_parsed or status == "parsed" else (
                current["last_parse_at"] if current else None
            )
            conn.execute(
                """
                INSERT INTO ragflow_sync_state(
                  asset_id, dataset_id, document_ids_json, content_hash, status,
                  last_upload_at, last_parse_at, response_json, error
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(asset_id, dataset_id) DO UPDATE SET
                  document_ids_json=excluded.document_ids_json,
                  content_hash=excluded.content_hash,
                  status=excluded.status,
                  last_upload_at=excluded.last_upload_at,
                  last_parse_at=excluded.last_parse_at,
                  response_json=excluded.response_json,
                  error=excluded.error
                """,
                (
                    asset_id,
                    dataset_id,
                    document_ids_json,
                    content_hash,
                    status,
                    last_upload_at,
                    last_parse_at,
                    response_json,
                    error,
                ),
            )


def _tokens(text: str) -> list[str]:
    raw = re.findall(r"[A-Za-z_][A-Za-z0-9_]*|[\u4e00-\u9fff]+", text.lower())
    tokens = []
    for token in raw:
        tokens.append(token)
        if "_" in token:
            tokens.extend(part for part in token.split("_") if part)
    return tokens
