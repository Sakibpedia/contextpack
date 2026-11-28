<div align="center">

# PocketRAG

**Local retrieval-augmented generation with BM25 ranking and source citations. Zero dependencies.**

[![Tests](https://github.com/Sakibpedia/pocket-rag/actions/workflows/test.yml/badge.svg)](https://github.com/Sakibpedia/pocket-rag/actions/workflows/test.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)
![Dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen)
![License](https://img.shields.io/badge/license-MIT-blue)

</div>

> Inspired by the RAG/knowledge platforms that dominate AI tooling today (Dify, Firecrawl, LlamaIndex). This is an **original, dependency-free implementation** — no vendored code, no service, no API key.

## What it does

```
documents -> paragraph-aware chunking -> BM25 index -> grounded answer + [file:line] citations
```

- **Chunking** keeps paragraph boundaries and line numbers, with configurable overlap.
- **BM25** (Okapi, k1/b tunable) is implemented from scratch — no search library.
- **Citations** are mandatory: every answer names the exact source lines it used.
- **Bring your own model**: pass any `answer_fn` callable; the default is extractive and works offline.
- **Portable index**: `to_dict` / `from_dict` round-trip to JSON.

## CLI

```bash
python -m rag index ./docs --out rag-index.json
python -m rag ask "How do I make tomato soup?" --index rag-index.json
python -m rag ask "basil" --json
```

## Library

```python
from rag import BM25Index, answer, chunk_text

index = BM25Index(synonyms={"tomato": ["tomatoes"]})
index.add(chunk_text(open("notes.md").read(), source="notes.md"))

result = answer(index, "What does the guide say about tomatoes?")
print(result["answer"], result["sources"])

# With your own LLM:
result = answer(index, "...", answer_fn=my_llm_callable)
```

## Why extractive is a feature

No model means no hallucination, no API key and no network. When you do plug in a model, it receives only the retrieved passages with citations, so the answer stays grounded.

## Tests

```bash
python -m unittest discover -s tests     # 16 tests, no dependencies
```

MIT licensed.
