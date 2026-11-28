"""Core logic for ContextPack: turn a repository into an LLM-ready bundle."""

from __future__ import annotations

import fnmatch
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

__all__ = [
    "ContextPack",
    "build_context",
    "estimate_tokens",
    "redact_secrets",
    "collect_files",
    "DEFAULT_IGNORE_DIRS",
]

DEFAULT_IGNORE_DIRS = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "node_modules",
        "__pycache__",
        ".venv",
        "venv",
        "dist",
        "build",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".idea",
        ".vscode",
        ".next",
        ".tox",
    }
)

TEXT_EXTENSIONS = frozenset(
    {
        ".py", ".pyi", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx",
        ".go", ".rs", ".java", ".kt", ".kts", ".c", ".h", ".cpp", ".hpp",
        ".cs", ".rb", ".php", ".swift", ".scala", ".sh", ".bash", ".zsh",
        ".ps1", ".bat", ".sql", ".html", ".htm", ".css", ".scss", ".less",
        ".md", ".mdx", ".rst", ".txt", ".json", ".jsonc", ".yaml", ".yml",
        ".toml", ".ini", ".cfg", ".env", ".xml", ".svg", ".gradle",
        ".tf", ".tfvars", ".proto", ".graphql", ".dockerfile", ".lock",
    }
)

TEXT_FILENAMES = frozenset(
    {"Dockerfile", "Makefile", "CMakeLists.txt", "README", "LICENSE", ".gitignore"}
)

MAX_FILE_BYTES = 200_000

_SECRET_ASSIGNMENT = re.compile(
    r"(?im)\b(api[_-]?key|secret|token|password|passwd|authorization|bearer)"
    r"(\s*[:=]\s*)([\"']?)([A-Za-z0-9_\-./+=]{12,})([\"']?)"
)
_PRIVATE_KEY = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----",
    re.DOTALL,
)
_GITHUB_TOKEN = re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")
_AWS_KEY = re.compile(r"\bAKIA[0-9A-Z]{16}\b")


def estimate_tokens(text: str) -> int:
    """Cheap, dependency-free approximation: ~4 characters per token."""
    return max(1, len(text) // 4)


def redact_secrets(text: str) -> str:
    """Replace obvious credentials before text leaves the machine."""
    text = _SECRET_ASSIGNMENT.sub(lambda m: f"{m.group(1)}{m.group(2)}{m.group(3)}[REDACTED]{m.group(5)}", text)
    text = _PRIVATE_KEY.sub("[REDACTED PRIVATE KEY]", text)
    text = _GITHUB_TOKEN.sub("[REDACTED TOKEN]", text)
    return _AWS_KEY.sub("[REDACTED AWS KEY]", text)


def _is_text_file(path: Path) -> bool:
    return path.suffix.lower() in TEXT_EXTENSIONS or path.name in TEXT_FILENAMES


def _matches(patterns: Iterable[str], relative: str) -> bool:
    return any(fnmatch.fnmatch(relative, pattern) for pattern in patterns)


def collect_files(
    root: Path,
    *,
    include: Iterable[str] = (),
    exclude: Iterable[str] = (),
    ignore_dirs: Iterable[str] = DEFAULT_IGNORE_DIRS,
) -> list[Path]:
    """Return sorted text files below ``root`` that pass the filters."""
    include = tuple(include) or ("*",)
    exclude = tuple(exclude)
    ignore = frozenset(ignore_dirs)
    found: list[Path] = []

    for current, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in ignore and not d.startswith("."))
        for name in sorted(files):
            path = Path(current) / name
            relative = path.relative_to(root).as_posix()
            if not _matches(include, relative) or _matches(exclude, relative):
                continue
            if not _is_text_file(path):
                continue
            try:
                if path.stat().st_size > MAX_FILE_BYTES:
                    continue
            except OSError:
                continue
            found.append(path)
    return sorted(found, key=lambda p: p.relative_to(root).as_posix())


@dataclass
class ContextPack:
    """Result of a context build."""

    root: str
    text: str
    files: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    estimated_tokens: int = 0
    truncated: bool = False

    def to_dict(self) -> dict:
        return {
            "root": self.root,
            "estimated_tokens": self.estimated_tokens,
            "truncated": self.truncated,
            "files": self.files,
            "skipped": self.skipped,
            "text": self.text,
        }


def build_context(
    root: str | Path,
    *,
    include: Iterable[str] = (),
    exclude: Iterable[str] = (),
    max_tokens: int | None = None,
    redact: bool = True,
) -> ContextPack:
    """Build a single text bundle describing ``root`` for an LLM.

    Files are added in path order until ``max_tokens`` is reached. The tree of
    *considered* files is always included so the model knows what was skipped.
    """
    root_path = Path(root).expanduser().resolve()
    if not root_path.is_dir():
        raise NotADirectoryError(f"Not a directory: {root_path}")
    if max_tokens is not None and max_tokens < 1:
        raise ValueError("max_tokens must be >= 1")

    files = collect_files(root_path, include=include, exclude=exclude)
    header = [
        f"# Repository context: {root_path.name}",
        "",
        "## File tree",
        "",
    ]
    for path in files:
        header.append(f"- {path.relative_to(root_path).as_posix()}")
    header.extend(["", "## File contents", ""])

    included: list[str] = []
    skipped: list[str] = []
    sections: list[str] = []
    used = estimate_tokens("\n".join(header))
    truncated = False

    for path in files:
        relative = path.relative_to(root_path).as_posix()
        try:
            content = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            skipped.append(relative)
            continue
        if redact:
            content = redact_secrets(content)

        section = f"### {relative}\n\n```\n{content.rstrip()}\n```\n"
        cost = estimate_tokens(section)
        if max_tokens is not None and used + cost > max_tokens:
            truncated = True
            skipped.append(relative)
            continue

        sections.append(section)
        included.append(relative)
        used += cost

    text = "\n".join(header + sections)
    return ContextPack(
        root=str(root_path),
        text=text,
        files=included,
        skipped=skipped,
        estimated_tokens=estimate_tokens(text),
        truncated=truncated,
    )
