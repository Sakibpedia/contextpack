"""ContextPack — repository to LLM context, with secrets redacted."""

from .core import (
    ContextPack,
    build_context,
    collect_files,
    estimate_tokens,
    find_secrets,
    redact_secrets,
)

__version__ = "0.1.0"

__all__ = [
    "ContextPack",
    "__version__",
    "build_context",
    "collect_files",
    "estimate_tokens",
    "find_secrets",
    "redact_secrets",
]
