"""Core logic for ContextPack: turn a repository into an LLM-ready bundle."""

from __future__ import annotations

import fnmatch
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable

__all__ = [
    "ContextPack",
    "build_context",
    "estimate_tokens",
    "find_secrets",
    "redact_secrets",
    "collect_files",
    "DEFAULT_IGNORE_DIRS",
    "SECRET_FILENAMES",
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

# Credential files are never bundled, even with redaction enabled: regex
# redaction is best-effort and these files have no legitimate place in a pack.
SECRET_FILENAMES = frozenset(
    {".env", ".env.local", ".env.production", ".npmrc", ".netrc", "id_rsa"}
)

MAX_FILE_BYTES = 200_000

# The name part deliberately allows UPPER_SNAKE_CASE prefixes so that
# OPENAI_API_KEY, DATABASE_PASSWORD, MY_APP_TOKEN etc. are covered too.
_SECRET_ASSIGNMENT = re.compile(
    r"(?im)\b(?P<name>(?:[A-Za-z0-9]+[_-])*"
    r"(?:api[_-]?key|secret|token|password|passwd|authorization|bearer))\b"
    r"(?P<sep>\s*[:=]\s*)(?P<quote>[\"']?)"
    r"(?P<value>[A-Za-z0-9_\-./+=]{12,})(?P<close>[\"']?)"
)
_PRIVATE_KEY = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----",
    re.DOTALL,
)
_GITHUB_TOKEN = re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")
_AWS_KEY = re.compile(r"\bAKIA[0-9A-Z]{16}\b")
_OPENAI_KEY = re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b")
_GOOGLE_KEY = re.compile(r"\bAIza[0-9A-Za-z_-]{35,}\b")
_SLACK_TOKEN = re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")
_STRIPE_KEY = re.compile(r"\bsk_live_[A-Za-z0-9]{10,}\b")
_JWT = re.compile(
    r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"
)


def _redact_assignment(match: "re.Match[str]") -> str:
    """Keep the key name and punctuation, drop only the value."""
    return (
        f"{match.group('name')}{match.group('sep')}{match.group('quote')}"
        f"[REDACTED]{match.group('close')}"
    )


# Specific credential formats are checked before generic name=value pairs so a
# provider token is labelled precisely instead of as an anonymous assignment.
_SECRET_PATTERNS: tuple[
    tuple[str, "re.Pattern[str]", str | Callable[["re.Match[str]"], str]], ...
] = (
    ("private_key", _PRIVATE_KEY, "[REDACTED PRIVATE KEY]"),
    ("github_token", _GITHUB_TOKEN, "[REDACTED TOKEN]"),
    ("aws_access_key", _AWS_KEY, "[REDACTED AWS KEY]"),
    ("openai_key", _OPENAI_KEY, "[REDACTED TOKEN]"),
    ("google_api_key", _GOOGLE_KEY, "[REDACTED TOKEN]"),
    ("slack_token", _SLACK_TOKEN, "[REDACTED TOKEN]"),
    ("stripe_key", _STRIPE_KEY, "[REDACTED TOKEN]"),
    ("jwt", _JWT, "[REDACTED TOKEN]"),
    ("credential_assignment", _SECRET_ASSIGNMENT, _redact_assignment),
)


def estimate_tokens(text: str) -> int:
    """Cheap, dependency-free approximation: ~4 characters per token."""
    return max(1, len(text) // 4)


def find_secrets(text: str) -> list[str]:
    """Return labels for the credential patterns found in ``text``.

    Useful for reporting what a pack had to sanitise without exposing values.
    """
    return [label for label, pattern, _ in _SECRET_PATTERNS if pattern.search(text)]


def redact_secrets(text: str) -> str:
    """Replace obvious credentials before text leaves the machine."""
    for _, pattern, replacement in _SECRET_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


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
            if path.name in SECRET_FILENAMES:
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
