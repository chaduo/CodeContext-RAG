from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SUPPORTED_SUFFIXES = {".md", ".txt", ".json", ".csv", ".py"}


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def tokenize(text: str) -> set[str]:
    return set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*|[\u4e00-\u9fff]+", text.lower()))


def split_words(text: str) -> set[str]:
    words = set()
    for token in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text.lower()):
        words.add(token)
        words.update(part for part in token.split("_") if part)
    return words


def parse_colon_metadata(text: str) -> dict:
    metadata = {}
    for line in text.splitlines()[:30]:
        match = re.match(r"^([A-Za-z][A-Za-z0-9 _-]{1,40}):\s*(.+)$", line.strip())
        if not match:
            continue
        key = match.group(1).strip().lower().replace(" ", "_").replace("-", "_")
        metadata[key] = match.group(2).strip()
    return metadata


def first_heading(text: str, fallback: str) -> str:
    for line in text.splitlines():
        if line.startswith("#"):
            return line.lstrip("#").strip() or fallback
    return fallback


def infer_source_type(path: Path, text: str) -> str:
    name = path.name.lower()
    title = first_heading(text, path.stem).lower()
    blob = f"{name}\n{title}"
    if path.suffix.lower() == ".py":
        return "code"
    if "issue" in blob or "bug" in blob:
        return "issue"
    if "experiment" in blob or "eval" in blob or "ablation" in blob:
        return "experiment"
    if "paper" in blob or "论文" in blob:
        return "paper_note"
    if name.startswith("readme"):
        return "readme"
    if "meeting" in blob or "minutes" in blob or "会议" in blob:
        return "meeting_note"
    return "note"


def infer_tags(path: Path, text: str, metadata: dict, source_type: str) -> list[str]:
    blob = f"{path.name}\n{text}".lower()
    tags = {source_type}
    for key in ("project", "module", "experiment", "status"):
        value = metadata.get(key)
        if value:
            tags.add(value.lower().replace(" ", "-"))

    keyword_tags = {
        "sentiment": ["sentiment", "情感"],
        "empty-title": ["empty title", "empty-title", "title"],
        "fallback": ["fallback", "回退"],
        "data-quality": ["drop", "blank", "empty", "sample", "数据"],
        "body-preview": ["body[:80]", "body preview", "article body"],
        "agent-failure": ["agent failure", "tool call failed", "did not edit"],
    }
    for tag, markers in keyword_tags.items():
        if any(marker in blob for marker in markers):
            tags.add(tag)
    return sorted(tags)


def extract_constraints(text: str) -> list[str]:
    constraints = []
    for raw_line in text.splitlines():
        line = raw_line.strip().strip("-").strip()
        if not line:
            continue
        lowered = line.lower()
        if (
            lowered.startswith("do not")
            or " should " in f" {lowered} "
            or " must " in f" {lowered} "
            or "body[:80]" in line
            or "\"unknown\"" in line
            or "unknown" == lowered
        ):
            constraints.append(line)
    return sorted(dict.fromkeys(constraints))


def chunk_markdown_sections(text: str) -> list[dict]:
    sections = []
    current_heading = "Document"
    current_lines: list[str] = []

    def flush() -> None:
        content = "\n".join(current_lines).strip()
        if content:
            sections.append(
                {
                    "chunk_id": len(sections),
                    "heading": current_heading,
                    "content": content,
                    "constraints": extract_constraints(content),
                }
            )

    for line in text.splitlines():
        if line.startswith("#"):
            flush()
            current_heading = line.lstrip("#").strip() or "Document"
            current_lines = [line]
        else:
            current_lines.append(line)
    flush()
    if not sections and text.strip():
        sections.append(
            {
                "chunk_id": 0,
                "heading": "Document",
                "content": text.strip(),
                "constraints": extract_constraints(text),
            }
        )
    return sections


def build_symbol_catalog(repo_dir: Path | None) -> list[dict]:
    if not repo_dir or not repo_dir.exists():
        return []

    symbols = []
    for path in sorted(repo_dir.rglob("*.py")):
        relative = str(path.relative_to(repo_dir))
        try:
            tree = ast.parse(read_text(path))
        except SyntaxError:
            continue
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                symbols.append(
                    {
                        "symbol": f"{relative}::{node.name}",
                        "file_path": relative,
                        "symbol_name": node.name,
                        "symbol_type": "class",
                        "tokens": split_words(f"{relative} {node.name}"),
                    }
                )
                for child in node.body:
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        name = f"{node.name}.{child.name}"
                        symbols.append(
                            {
                                "symbol": f"{relative}::{name}",
                                "file_path": relative,
                                "symbol_name": name,
                                "symbol_type": "method",
                                "tokens": split_words(f"{relative} {name}"),
                            }
                        )
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                symbols.append(
                    {
                        "symbol": f"{relative}::{node.name}",
                        "file_path": relative,
                        "symbol_name": node.name,
                        "symbol_type": "function",
                        "tokens": split_words(f"{relative} {node.name}"),
                    }
                )
    return symbols


def link_symbols(text: str, symbol_catalog: list[dict], limit: int = 5) -> list[str]:
    content_tokens = split_words(text)
    scored = []
    for item in symbol_catalog:
        overlap = content_tokens & item["tokens"]
        score = len(overlap)
        if item["symbol_name"].lower() in text.lower():
            score += 3
        if item["file_path"].lower() in text.lower():
            score += 2
        if score:
            scored.append((score, item["symbol"]))
    scored.sort(key=lambda pair: (-pair[0], pair[1]))
    return [symbol for _, symbol in scored[:limit]]


def build_entry(path: Path, knowledge_dir: Path, symbol_catalog: list[dict], project: str) -> dict:
    text = read_text(path)
    relative = str(path.relative_to(knowledge_dir))
    metadata = parse_colon_metadata(text)
    source_type = infer_source_type(path, text)
    title = first_heading(text, path.stem)
    chunks = chunk_markdown_sections(text) if path.suffix.lower() == ".md" else [
        {
            "chunk_id": 0,
            "heading": title,
            "content": text.strip(),
            "constraints": extract_constraints(text),
        }
    ]
    linked_symbols = link_symbols(text, symbol_catalog)

    return {
        "doc_id": path.stem,
        "title": title,
        "source_type": source_type,
        "source_uri": relative,
        "project": metadata.get("project", project),
        "module": metadata.get("module", ""),
        "status": metadata.get("status", "active"),
        "tags": infer_tags(path, text, metadata, source_type),
        "linked_symbols": linked_symbols,
        "content_hash": sha256_text(text),
        "created_at": datetime.fromtimestamp(path.stat().st_ctime, timezone.utc).isoformat(),
        "updated_at": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(),
        "parser": "local_fs_v1",
        "chunk_count": len(chunks),
        "constraints": sorted(dict.fromkeys(item for chunk in chunks for item in chunk["constraints"])),
        "chunks": [
            {
                "chunk_id": chunk["chunk_id"],
                "heading": chunk["heading"],
                "constraint_count": len(chunk["constraints"]),
                "content_preview": chunk["content"][:240],
            }
            for chunk in chunks
        ],
    }


def ingest_knowledge(knowledge_dir: Path, repo_dir: Path | None, project: str) -> dict:
    symbol_catalog = build_symbol_catalog(repo_dir)
    entries = []
    for path in sorted(knowledge_dir.rglob("*")):
        if not path.is_file():
            continue
        if path.name == "manifest.json":
            continue
        if path.suffix.lower() not in SUPPORTED_SUFFIXES:
            continue
        entries.append(build_entry(path, knowledge_dir, symbol_catalog, project))

    now = datetime.now(timezone.utc).isoformat()
    return {
        "schema_version": 1,
        "generated_at": now,
        "knowledge_dir": str(knowledge_dir),
        "repo_dir": str(repo_dir) if repo_dir else "",
        "project": project,
        "entry_count": len(entries),
        "symbol_catalog_count": len(symbol_catalog),
        "entries": entries,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--knowledge-dir", required=True)
    parser.add_argument("--repo-dir", default="")
    parser.add_argument("--project", default="news-public-opinion")
    parser.add_argument("--manifest-output", default="")
    parser.add_argument("--report-output", default="reports/W8_KNOWLEDGE_INDEX.json")
    args = parser.parse_args()

    knowledge_dir = (ROOT / args.knowledge_dir).resolve()
    repo_dir = (ROOT / args.repo_dir).resolve() if args.repo_dir else None
    payload = ingest_knowledge(knowledge_dir, repo_dir, args.project)

    manifest_output = Path(args.manifest_output) if args.manifest_output else knowledge_dir / "manifest.json"
    if not manifest_output.is_absolute():
        manifest_output = ROOT / manifest_output
    manifest_output.parent.mkdir(parents=True, exist_ok=True)
    manifest_output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if args.report_output:
        report_output = ROOT / args.report_output
        report_output.parent.mkdir(parents=True, exist_ok=True)
        report_output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
