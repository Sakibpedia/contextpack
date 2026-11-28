"""Run a tiny RAG demo without creating any files on disk."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rag import BM25Index, answer, chunk_text

DOCS = {
    "guide.md": (
        "# Care guide\n\n"
        "Tomatoes need at least six hours of sun and well-drained soil. "
        "Water deeply twice a week during summer.\n\n"
        "Basil grows best in warm weather and prefers morning sun.\n"
    ),
    "faq.md": "# FAQ\n\nReturn tomatoes to the store within seven days with a receipt.\n",
}

index = BM25Index(synonyms={"tomato": ["tomatoes"]})
for name, text in DOCS.items():
    index.add(chunk_text(text, source=name, size=40, overlap=6))

for question in ("How much sun do tomatoes need?", "What is the return window?"):
    result = answer(index, question)
    print(f"Q: {question}\nA: {result['answer']}\nSources: {result['sources']}\n")
