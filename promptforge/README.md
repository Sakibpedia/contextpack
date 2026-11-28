<div align="center">

# PromptForge

**Versioned prompt templates, static linting, and offline A/B scoring. Zero dependencies.**

[![Tests](https://github.com/Sakibpedia/promptforge/actions/workflows/test.yml/badge.svg)](https://github.com/Sakibpedia/promptforge/actions/workflows/test.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)
![Dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen)
![License](https://img.shields.io/badge/license-MIT-blue)

</div>

> Inspired by community prompt hubs and template systems. This is an **original implementation**: no scraped prompts, no service, no API key.

## What it does

- **Templates** with strict variable validation — missing or unknown variables fail loudly.
- **Lint** for undeclared/unused variables, credential-like strings, injection phrases, role markup and token budgets.
- **Registry** with semantic version bumps when a prompt changes, tags, and JSON persistence.
- **A/B comparison** with deterministic keyword scoring offline, or plug in an LLM judge via `score_fn`.

## CLI

```bash
python -m promptforge render template.json --values '{"name":"Sakib"}'
python -m promptforge lint template.json --max-tokens 200
python -m promptforge compare greeting a.json b.json --cases cases.json
```

## Library

```python
from promptforge import PromptTemplate, PromptRegistry, lint, Case, compare

prompt = PromptTemplate(
    name="summarize",
    text="Summarize {text} in one sentence.",
    variables={"text": "source text"},
    tags=["work"],
)
print(prompt.render({"text": "..."}))
print([f.to_dict() for f in lint(prompt)])

registry = PromptRegistry()
registry.add(prompt)
registry.add(PromptTemplate(name="summarize", text="Briefly: {text}"))  # -> 1.0.1
registry.save("prompts.json")

result = compare(
    "summarize",
    {"a": prompt, "b": PromptTemplate(name="b", text="One line about {text}", variables={"text": "x"})},
    [Case({"text": "cats"}, ["cats"])],
)
print(result.winner, result.scores)
```

## Why lint matters

Prompts are code now. A stray credential, an unresolved `{variable}`, or an "ignore previous instructions" line can break a production agent. PromptForge catches those before they ship — without sending your prompts anywhere.

## Tests

```bash
python -m unittest discover -s tests     # 25 tests, no dependencies
```

MIT licensed.
