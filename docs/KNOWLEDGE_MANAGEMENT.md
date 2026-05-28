# Knowledge Management Layer

This document explains the local knowledge management layer added after the AST chunker work.

The goal is not to upload random files into a vector database. The goal is to make every knowledge document traceable, typed, tagged, hash-checked, and linked to code symbols before it is used by the coding agent.

## Architecture

```text
Local files / future connectors
  -> ingest_knowledge.py
  -> knowledge/manifest.json
  -> retrieve_knowledge_context()
  -> ContextPack
  -> Mini Claude / local model
  -> AST Guard + unittest harness
```

RAGFlow connectors answer "where data comes from". This layer answers "how the data is governed before retrieval".

## Current Scope

Implemented now:

- Local knowledge directory ingestion.
- Markdown/text/json/csv/python file scanning.
- `manifest.json` generation.
- Content hash tracking.
- Source type inference, such as `issue` and `experiment`.
- Tag extraction.
- Constraint extraction.
- AST symbol catalog extraction from `repo_before`.
- Knowledge document to code symbol linking.
- Manifest-aware retrieval.
- Knowledge QA verification.

Not implemented yet:

- RAGFlow API upload.
- Incremental connector sync.
- Enterprise permission filtering.
- Multi-user audit log.
- GitLab/Jira/Confluence live connectors.

## Manifest

Each knowledge directory can contain a generated `manifest.json`.

Example:

```json
{
  "doc_id": "history_issue_empty_title",
  "title": "History Issue: empty title sentiment crash",
  "source_type": "issue",
  "source_uri": "history_issue_empty_title.md",
  "project": "news-public-opinion",
  "module": "sentiment",
  "status": "active",
  "tags": ["data-quality", "empty-title", "issue", "sentiment"],
  "linked_symbols": ["sentiment_pipeline.py::build_sentiment_input"],
  "content_hash": "...",
  "parser": "local_fs_v1",
  "constraints": ["Do not drop empty-title samples."]
}
```

The important fields are:

| Field | Meaning |
| --- | --- |
| `doc_id` | Stable document identity. |
| `source_type` | Document type, such as `issue`, `experiment`, `paper_note`, `readme`. |
| `source_uri` | Path under the knowledge directory. |
| `status` | Only `active` documents are used by retrieval. |
| `tags` | Search and filtering hints. |
| `linked_symbols` | Code symbols likely related to the document. |
| `content_hash` | Used to detect stale manifest entries. |
| `constraints` | Task-relevant requirements extracted from the document. |

## Ingestion

Generate a manifest for the current news sentiment case:

```powershell
cd 项目/agentic-rag
python agent-lab/ingest_knowledge.py `
  --knowledge-dir eval-harness/cases/case_004_empty_title_sentiment/knowledge `
  --repo-dir eval-harness/cases/case_004_empty_title_sentiment/repo_before `
  --project news-public-opinion `
  --report-output reports/W8_KNOWLEDGE_INDEX.json
```

Outputs:

- `eval-harness/cases/case_004_empty_title_sentiment/knowledge/manifest.json`
- `reports/W8_KNOWLEDGE_INDEX.json`

## Retrieval

`retrieve_knowledge_context()` now checks for `knowledge/manifest.json`.

If a manifest exists:

- only active entries are loaded;
- metadata is attached to retrieval results;
- ContextPack can show document type, tags, constraints, and linked symbols.

If no manifest exists:

- the old behavior remains;
- files are read directly from the knowledge directory.

## QA

Run knowledge QA:

```powershell
python agent-lab/eval_knowledge_qa.py `
  --case eval-harness/cases/case_004_empty_title_sentiment `
  --mode doc_rag_plus_ast `
  --output reports/W8_KNOWLEDGE_QA.json
```

The QA checks:

- manifest exists;
- document files exist;
- content hashes match;
- required metadata is present;
- expected docs are retrieved;
- expected code symbols are retrieved or linked;
- expected constraints appear in returned context.

Current expected result:

```text
manifest ok: true
doc_recall: 1.0
symbol_recall: 1.0
linked_symbol_recall: 1.0
constraint_recall: 1.0
```

## How This Maps To RAGFlow Data Sources

The local manifest layer should remain even after RAGFlow connectors are added.

Recommended connector mapping:

| Source | When to use |
| --- | --- |
| LocalFS / WebDAV / SeaFile | Lab file server, paper notes, experiment records. |
| GitLab | Private repo, issues, merge requests, code review records. |
| Jira | Team issue tracking and comments. |
| Confluence | Lab wiki, design docs, meeting notes. |
| Notion | Only if the workspace is allowed by the privacy policy. |
| S3 / MinIO | Batch experiment artifacts and reports. |
| PostgreSQL / MySQL | Structured experiment metadata. |
| REST API | Custom internal source that exports git/issue/experiment data. |

For private lab code, prefer self-hosted GitLab, Gitea, WebDAV, SeaFile, or internal S3/MinIO over public GitHub.

## Next Steps

Recommended implementation order:

1. Add more source types under `knowledge/`, such as `papers/`, `experiments/`, and `meetings/`.
2. Add more realistic cases, each with an expected `manifest.json`.
3. Add incremental indexing by comparing `content_hash`.
4. Add permission fields, such as `visibility` and `allowed_roles`.
5. Add a RAGFlow sync script that uploads manifest-approved chunks only.
