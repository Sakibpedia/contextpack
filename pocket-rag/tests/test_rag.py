import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from rag import BM25Index, answer, chunk_text
from rag.chunking import Chunk
from rag.cli import main

DOCS = {
    "intro.md": "# Garden\n\nTomatoes need full sun and rich soil. Water them daily in summer.\n\nBasil prefers warm nights.\n",
    "recipes.md": "# Recipes\n\nTomato soup uses ripe tomatoes, onion and basil. Simmer for twenty minutes.\n",
}


class RAGTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for name, text in DOCS.items():
            (self.root / name).write_text(text, encoding="utf-8")
        self.index = BM25Index()
        for name, text in DOCS.items():
            self.index.add(chunk_text(text, source=name, size=20, overlap=4))

    def tearDown(self):
        self.tmp.cleanup()

    def test_chunking_preserves_text_and_line_numbers(self):
        chunks = chunk_text(DOCS["intro.md"], source="intro.md", size=12, overlap=2)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(isinstance(c, Chunk) for c in chunks))
        self.assertEqual(chunks[0].start_line, 1)
        self.assertTrue(all(c.source == "intro.md" for c in chunks))

    def test_chunking_validates_arguments(self):
        with self.assertRaises(ValueError):
            chunk_text("x", size=5)
        with self.assertRaises(ValueError):
            chunk_text("x", size=100, overlap=100)

    def test_chunking_empty_text(self):
        self.assertEqual(chunk_text("   "), [])

    def test_tokenizer(self):
        from rag.index import tokenize

        self.assertEqual(tokenize("Hello, WORLD!"), ["hello", "world"])

    def test_index_adds_chunks(self):
        self.assertGreater(len(self.index.chunks), 0)

    def test_search_ranks_relevant_chunk_first(self):
        results = self.index.search("tomato soup recipe", top_k=1)
        self.assertEqual(len(results), 1)
        self.assertIn("tomato", results[0].chunk.text.lower())

    def test_search_respects_top_k(self):
        self.assertLessEqual(len(self.index.search("tomato", top_k=2)), 2)

    def test_search_on_empty_index(self):
        self.assertEqual(BM25Index().search("anything"), [])

    def test_synonyms_expand_query(self):
        index = BM25Index(synonyms={"tomato": ["tomatoes"]})
        for name, text in DOCS.items():
            index.add(chunk_text(text, source=name, size=20, overlap=4))
        self.assertTrue(index.search("tomato"))

    def test_index_serialization_roundtrip(self):
        restored = BM25Index.from_dict(json.loads(json.dumps(self.index.to_dict())))
        self.assertEqual(len(restored.chunks), len(self.index.chunks))
        self.assertTrue(restored.search("basil"))

    def test_answer_is_extractive_and_cited(self):
        result = answer(self.index, "How do I make tomato soup?")
        self.assertTrue(result["grounded"])
        self.assertTrue(result["sources"])
        self.assertTrue(any(":" in source for source in result["sources"]))

    def test_answer_with_custom_llm(self):
        seen = []
        result = answer(self.index, "tomato", answer_fn=lambda prompt: seen.append(prompt) or "LLM answer")
        self.assertEqual(result["answer"], "LLM answer")
        self.assertIn("Question: tomato", seen[0])

    def test_answer_with_no_results(self):
        result = answer(BM25Index(), "anything")
        self.assertFalse(result["grounded"])
        self.assertEqual(result["sources"], [])

    def test_cli_index_and_ask(self):
        out = self.root / "index.json"
        with patch("sys.stderr"):
            self.assertEqual(main(["index", str(self.root), "--out", str(out)]), 0)
            with patch("sys.stdout") as stdout:
                self.assertEqual(main(["ask", "tomato soup", "--index", str(out)]), 0)
        self.assertTrue(stdout.write.called)

    def test_cli_ask_json(self):
        out = self.root / "index.json"
        with patch("sys.stderr"):
            main(["index", str(self.root), "--out", str(out)])
            with patch("sys.stdout") as stdout:
                main(["ask", "basil", "--index", str(out), "--json"])
        self.assertTrue(stdout.write.called)

    def test_cli_missing_index_returns_error(self):
        with patch("sys.stderr"):
            self.assertEqual(main(["ask", "x", "--index", str(self.root / "none.json")]), 2)


if __name__ == "__main__":
    unittest.main()
