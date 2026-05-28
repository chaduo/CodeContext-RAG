from __future__ import annotations

import fnmatch
import hashlib
import re
from pathlib import Path


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def slug(value: str) -> str:
    value = re.sub(r"[^A-Za-z0-9_.-]+", "_", value.strip())
    return value.strip("_")[:160] or "asset"


def stable_asset_id(source_id: str, relative_path: str, suffix: str = "") -> str:
    base = f"{source_id}:{relative_path}:{suffix}"
    digest = hashlib.sha1(base.encode("utf-8")).hexdigest()[:12]
    return f"{slug(source_id)}_{slug(relative_path)}_{digest}"


def iter_included_files(root: Path, include: list[str], exclude: list[str]) -> list[Path]:
    files: list[Path] = []
    for pattern in include or ["**/*"]:
        for path in root.glob(pattern):
            if not path.is_file():
                continue
            rel = path.relative_to(root).as_posix()
            if any(fnmatch.fnmatch(rel, item) for item in exclude):
                continue
            files.append(path)
    return sorted(set(files))

