<div align="center">

# FlowForge

**A tiny, auditable AI workflow engine: DAGs, branches, retries, tools and full execution traces. Zero dependencies.**

[![Tests](https://github.com/Sakibpedia/flowforge/actions/workflows/test.yml/badge.svg)](https://github.com/Sakibpedia/flowforge/actions/workflows/test.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)
![Dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen)
![License](https://img.shields.io/badge/license-MIT-blue)

</div>

> Inspired by visual AI workflow platforms like n8n and Dify. This is an **original, code-first implementation** — workflows are JSON, execution is deterministic, and every step is traceable.

## Why

Visual workflow tools are great until you need version control, tests, or a deterministic replay. FlowForge keeps the useful model — nodes, edges, branches, retries, tools — in a format you can diff and test.

```
start -> transform -> condition --true--> tool -> end
                           \----false---> end
```

- **Validated graphs**: unique ids, known types, reachable nodes, exactly one start.
- **Safe expression language**: comparisons, `and`/`or`/`not`, membership, lists — no calls or attributes.
- **Branches** via edge labels (`true` / `false`).
- **Retries** with exponential backoff (injectable sleep, so tests stay instant).
- **Guardrails**: step budget, cycle detection, unknown-tool failure.
- **Full trace**: every node records status, detail and timestamp (injectable clock).

## Quick start

```bash
python -m flowforge validate examples/greeting.json
python -m flowforge explain examples/greeting.json
python -m flowforge run examples/greeting.json
```

## Library

```python
from flowforge import Edge, Node, Workflow, run

workflow = Workflow(
    "greeting",
    nodes=[
        Node("start", "start", {"values": {"name": "Sakib"}}),
        Node("make", "transform", {"template": "Hello {name}!", "assign": "message"}),
        Node("end", "end", {"template": "{message}"}),
    ],
    edges=[Edge("start", "make"), Edge("make", "end")],
)

result = run(workflow, {"my_tool": lambda: "call"})
print(result.output, result.success, result.to_dict())
```

Node types: `start`, `transform`, `condition`, `tool`, `end`. Tools are plain callables supplied by you — no plugin registry to install.

## Tests

```bash
python -m unittest discover -s tests     # 21 tests, no dependencies
```

MIT licensed.
