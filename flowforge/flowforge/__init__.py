"""FlowForge — a small, auditable AI workflow automation engine."""

from .executor import Execution, Event, evaluate, run
from .workflow import Edge, Node, Workflow, WorkflowError

__version__ = "0.1.0"

__all__ = [
    "Edge",
    "Event",
    "Execution",
    "Node",
    "Workflow",
    "WorkflowError",
    "__version__",
    "evaluate",
    "run",
]
