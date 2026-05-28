from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.config import SOURCES_CONFIG
from app.models.source import load_sources_config


DEFAULT_TIMEOUT_SECONDS = 30


@dataclass
class CodeGraphResult:
    ok: bool
    available: bool
    command: list[str]
    cwd: str
    data: Any = None
    stdout: str = ""
    stderr: str = ""
    returncode: int | None = None
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "available": self.available,
            "command": self.command,
            "cwd": self.cwd,
            "data": self.data,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "returncode": self.returncode,
            "error": self.error,
        }


@dataclass
class CodeGraphAdapter:
    repo_root: Path
    command: list[str] = field(default_factory=lambda: ["codegraph"])
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS

    @classmethod
    def from_sources_config(
        cls,
        config_path: Path = SOURCES_CONFIG,
        command: list[str] | str | None = None,
        timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    ) -> "CodeGraphAdapter":
        config = load_sources_config(config_path)
        repo_source = next(
            (source for source in config.sources if source.source_type == "local_git_repo"),
            None,
        )
        if repo_source is None:
            repo_root = config_path.parent.parent
        else:
            repo_root = (config_path.parent / repo_source.path).resolve()
        return cls(
            repo_root=repo_root,
            command=_normalize_command(command),
            timeout_seconds=timeout_seconds,
        )

    def is_available(self) -> bool:
        return _resolve_executable(self.command[0]) is not None or len(self.command) > 1

    def init(self, index: bool = True) -> CodeGraphResult:
        args = ["init"]
        if index:
            args.append("--index")
        return self._run(args)

    def index(self, force: bool = False, quiet: bool = True) -> CodeGraphResult:
        args = ["index"]
        if force:
            args.append("--force")
        if quiet:
            args.append("--quiet")
        return self._run(args)

    def sync(self) -> CodeGraphResult:
        return self._run(["sync"])

    def status(self) -> CodeGraphResult:
        return self._run(["status"])

    def query(self, search: str, kind: str | None = None, limit: int = 10) -> CodeGraphResult:
        args = ["query", search, "--limit", str(limit), "--json"]
        if kind:
            args.extend(["--kind", kind])
        return self._run(args, parse_json=True)

    def context(self, task: str, max_nodes: int = 8, output_format: str = "json") -> CodeGraphResult:
        args = ["context", task, "--max-nodes", str(max_nodes)]
        if output_format:
            args.extend(["--format", output_format])
        if output_format == "json":
            return self._run(args, parse_json=True)
        return self._run(args)

    def callers(self, symbol: str, limit: int = 10) -> CodeGraphResult:
        return self._run(["callers", symbol, "--limit", str(limit), "--json"], parse_json=True)

    def callees(self, symbol: str, limit: int = 10) -> CodeGraphResult:
        return self._run(["callees", symbol, "--limit", str(limit), "--json"], parse_json=True)

    def impact(self, symbol: str, depth: int = 2) -> CodeGraphResult:
        return self._run(["impact", symbol, "--depth", str(depth), "--json"], parse_json=True)

    def files(
        self,
        path: str | None = None,
        max_depth: int | None = None,
        filter_text: str | None = None,
    ) -> CodeGraphResult:
        args = ["files"]
        if path:
            args.append(path)
        if max_depth is not None:
            args.extend(["--max-depth", str(max_depth)])
        if filter_text:
            args.extend(["--filter", filter_text])
        args.append("--json")
        return self._run(args, parse_json=True)

    def affected(self, files: list[str]) -> CodeGraphResult:
        return self._run(["affected", *files, "--json"], parse_json=True)

    def trace(self, target: str, limit: int = 10, depth: int = 2) -> dict[str, Any]:
        query = self.query(target, limit=limit).to_dict()
        callers = self.callers(target, limit=limit).to_dict()
        callees = self.callees(target, limit=limit).to_dict()
        impact = self.impact(target, depth=depth).to_dict()
        return {
            "target": target,
            "backend": "colbymchenry/codegraph",
            "available": any(item["available"] for item in (query, callers, callees, impact)),
            "ok": any(item["ok"] for item in (query, callers, callees, impact)),
            "query": query,
            "callers": callers,
            "callees": callees,
            "impact": impact,
        }

    def _run(self, args: list[str], parse_json: bool = False) -> CodeGraphResult:
        command = _resolve_command(self.command)
        cwd = str(self.repo_root)
        if command is None:
            return CodeGraphResult(
                ok=False,
                available=False,
                command=[*self.command, *args],
                cwd=cwd,
                error=(
                    "codegraph CLI is not installed or not on PATH. "
                    "Install with: npm i -g @colbymchenry/codegraph"
                ),
            )
        full_command = [*command, *args]
        env = os.environ.copy()
        env.setdefault("NO_COLOR", "1")
        try:
            proc = subprocess.run(
                full_command,
                cwd=cwd,
                env=env,
                text=True,
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                timeout=self.timeout_seconds,
            )
        except Exception as error:
            return CodeGraphResult(
                ok=False,
                available=True,
                command=full_command,
                cwd=cwd,
                error=str(error),
            )

        data = None
        error = ""
        if parse_json and proc.stdout.strip():
            try:
                data = _parse_json_output(proc.stdout)
            except ValueError as exc:
                error = str(exc)
        return CodeGraphResult(
            ok=proc.returncode == 0 and not error,
            available=True,
            command=full_command,
            cwd=cwd,
            data=data,
            stdout=proc.stdout,
            stderr=proc.stderr,
            returncode=proc.returncode,
            error=error,
        )


def _parse_json_output(text: str) -> Any:
    stripped = text.strip()
    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        pass

    starts = [index for index in (stripped.find("{"), stripped.find("[")) if index >= 0]
    if not starts:
        raise ValueError("codegraph output did not contain JSON")
    start = min(starts)
    for end in range(len(stripped), start, -1):
        candidate = stripped[start:end].strip()
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            continue
    raise ValueError("failed to parse JSON from codegraph output")


def _normalize_command(command: list[str] | str | None) -> list[str]:
    if command is None:
        return ["codegraph"]
    if isinstance(command, str):
        return [part for part in command.split() if part]
    return command


def _resolve_command(command: list[str]) -> list[str] | None:
    if not command:
        return None
    resolved = _resolve_executable(command[0])
    if resolved is None and len(command) > 1:
        return command
    if resolved is None:
        return None
    return [resolved, *command[1:]]


def _resolve_executable(exe: str) -> str | None:
    path = Path(exe)
    if path.is_file():
        return str(path)
    resolved = shutil.which(exe)
    if resolved:
        # On Windows, npm shims often have both "codegraph" and
        # "codegraph.cmd". CreateProcess is much happier with the .cmd shim.
        if os.name == "nt" and not resolved.lower().endswith((".exe", ".cmd", ".bat")):
            cmd_path = resolved + ".cmd"
            if Path(cmd_path).is_file():
                return cmd_path
        return resolved
    return None
