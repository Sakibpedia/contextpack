"""PromptForge — versioned prompt templates, linting and offline A/B scoring."""

from .eval import Case, Comparison, compare
from .lint import Finding, lint
from .registry import PromptRegistry
from .template import PromptTemplate, TemplateError

__version__ = "0.1.0"

__all__ = [
    "Case",
    "Comparison",
    "Finding",
    "PromptRegistry",
    "PromptTemplate",
    "TemplateError",
    "__version__",
    "compare",
    "lint",
]
