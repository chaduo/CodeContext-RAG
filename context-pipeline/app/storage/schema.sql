CREATE TABLE IF NOT EXISTS assets (
  asset_id TEXT PRIMARY KEY,
  project_id TEXT NOT NULL,
  kb_id TEXT NOT NULL,
  asset_type TEXT NOT NULL,
  title TEXT NOT NULL,
  content TEXT NOT NULL,
  source_path TEXT NOT NULL,
  source_type TEXT NOT NULL,
  doc_version TEXT NOT NULL,
  content_hash TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'active',
  file_path TEXT,
  symbol_name TEXT,
  symbol_type TEXT,
  start_line INTEGER,
  end_line INTEGER,
  commit_hash TEXT,
  metadata_json TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_assets_project ON assets(project_id);
CREATE INDEX IF NOT EXISTS idx_assets_type ON assets(asset_type);
CREATE INDEX IF NOT EXISTS idx_assets_hash ON assets(content_hash);
CREATE INDEX IF NOT EXISTS idx_assets_symbol ON assets(symbol_name);
CREATE INDEX IF NOT EXISTS idx_assets_status ON assets(status);
CREATE INDEX IF NOT EXISTS idx_assets_source_path ON assets(source_path);

CREATE TABLE IF NOT EXISTS relations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  src_asset_id TEXT NOT NULL,
  relation_type TEXT NOT NULL,
  dst_asset_id TEXT NOT NULL,
  evidence_source TEXT,
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_rel_src ON relations(src_asset_id);
CREATE INDEX IF NOT EXISTS idx_rel_dst ON relations(dst_asset_id);

CREATE TABLE IF NOT EXISTS source_state (
  source_id TEXT PRIMARY KEY,
  source_type TEXT NOT NULL,
  source_path TEXT NOT NULL,
  last_sync_at TEXT,
  last_commit_hash TEXT,
  last_content_hash TEXT,
  status TEXT NOT NULL DEFAULT 'active'
);

CREATE TABLE IF NOT EXISTS ragflow_sync_state (
  asset_id TEXT NOT NULL,
  dataset_id TEXT NOT NULL,
  document_ids_json TEXT NOT NULL,
  content_hash TEXT NOT NULL,
  status TEXT NOT NULL,
  last_upload_at TEXT,
  last_parse_at TEXT,
  response_json TEXT NOT NULL,
  error TEXT,
  PRIMARY KEY(asset_id, dataset_id)
);

CREATE INDEX IF NOT EXISTS idx_ragflow_sync_dataset ON ragflow_sync_state(dataset_id);
CREATE INDEX IF NOT EXISTS idx_ragflow_sync_status ON ragflow_sync_state(status);
