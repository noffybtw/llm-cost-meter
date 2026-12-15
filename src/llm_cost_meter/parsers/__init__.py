"""Read JSONL usage logs: one provider object per line, shape detected per line.

A log line is the object the provider returned, plus optional keys the logger adds: `ts`
(ISO 8601 or Unix seconds) and `project`; the Claude Code CLI envelope has no timestamp, so its
`ts` must come from the logger. A successful CLI envelope names its models in `modelUsage`; a
logger `model` key is used only when `modelUsage` is empty (a failed call).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from ..records import Record
from . import anthropic, claude_cli, openai
from .common import ParseError

# Warning kinds that make --strict fail. A truncated last line is not one of them: it is what a
# log looks like while its writer is still running, and the lines before it are complete.
STRICT_KINDS = frozenset({"invalid-line", "unknown-shape"})


@dataclass(frozen=True)
class LogWarning:
    source: str
    kind: str  # truncated-last-line | invalid-line | unknown-shape
    message: str


@dataclass
class LogRead:
    records: list[Record] = field(default_factory=list)
    warnings: list[LogWarning] = field(default_factory=list)


def parse_line(obj: dict, source: str) -> list[Record] | None:
    """The records of one decoded line, or None if no parser knows the shape.

    One line can hold several records: a CLI envelope gives one per model it used.
    """
    if claude_cli.matches(obj):
        return claude_cli.parse(obj, source)
    if anthropic.matches(obj):
        return [anthropic.parse(obj, source)]
    shape = openai.matches(obj)
    if shape:
        return [openai.parse(obj, source, shape)]
    return None


def parse_object(obj: dict, source: str) -> Record | None:
    """The one record of a line that holds exactly one (tests and single-model lines)."""
    records = parse_line(obj, source)
    if records is None:
        return None
    if len(records) != 1:
        raise ValueError(f"{source}: {len(records)} records in one line")
    return records[0]


def read_text(text: str, name: str, out: LogRead) -> None:
    lines = text.split("\n")
    complete = text.endswith("\n")
    if complete:
        lines.pop()
    for n, line in enumerate(lines, 1):
        if not line.strip():
            continue
        source = f"{name}:{n}"
        last_unterminated = n == len(lines) and not complete
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            if last_unterminated:
                out.warnings.append(
                    LogWarning(source, "truncated-last-line", "truncated last line skipped")
                )
            else:
                out.warnings.append(LogWarning(source, "invalid-line", f"not JSON: {exc.msg}"))
            continue
        if not isinstance(obj, dict):
            out.warnings.append(LogWarning(source, "invalid-line", "not a JSON object"))
            continue
        try:
            records = parse_line(obj, source)
        except ParseError as exc:
            out.warnings.append(LogWarning(source, "invalid-line", str(exc)))
            continue
        if records is None:
            out.warnings.append(LogWarning(source, "unknown-shape", "no parser for this log shape"))
            continue
        out.records.extend(records)


def log_files(paths: list[Path]) -> list[Path]:
    """The log files under `paths`, each once: a file named twice is not counted twice."""
    files: list[Path] = []
    seen: set[Path] = set()
    for path in paths:
        for file in sorted(path.rglob("*.jsonl")) if path.is_dir() else [path]:
            if file.resolve() not in seen:
                seen.add(file.resolve())
                files.append(file)
    return files


def read_logs(paths: list[Path]) -> LogRead:
    out = LogRead()
    for path in log_files(paths):
        raw = path.read_bytes()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            out.warnings.append(LogWarning(path.as_posix(), "invalid-line", "file is not UTF-8"))
            continue
        read_text(text, path.as_posix(), out)
    return out
