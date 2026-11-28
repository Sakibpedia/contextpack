import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from contextpack import (
    __version__,
    build_context,
    collect_files,
    estimate_tokens,
    find_secrets,
    redact_secrets,
)
from contextpack.cli import main


class ContextPackTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "app.py").write_text("print('hello')\n", encoding="utf-8")
        (self.root / "README.md").write_text("# Demo\n", encoding="utf-8")
        (self.root / "notes.txt").write_text("plain text", encoding="utf-8")
        (self.root / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        (self.root / "node_modules").mkdir()
        (self.root / "node_modules" / "huge.js").write_text("ignored", encoding="utf-8")
        (self.root / ".hidden").mkdir()
        (self.root / ".hidden" / "secret.py").write_text("ignored", encoding="utf-8")
        (self.root / "pkg").mkdir()
        (self.root / "pkg" / "mod.py").write_text("x = 1\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_version(self):
        self.assertTrue(__version__)

    def test_estimate_tokens(self):
        self.assertEqual(estimate_tokens(""), 1)
        self.assertEqual(estimate_tokens("a" * 400), 100)

    def test_redact_api_key_assignment(self):
        text = 'api_key = "abcdefghijklmnop1234"'
        self.assertIn("[REDACTED]", redact_secrets(text))
        self.assertNotIn("abcdefghijklmnop1234", redact_secrets(text))

    def test_redact_github_and_aws_tokens(self):
        text = "ghp_abcdefghijklmnopqrstuvwxyz0123456789 and AKIAIOSFODNN7EXAMPLE"
        redacted = redact_secrets(text)
        self.assertIn("[REDACTED TOKEN]", redacted)
        self.assertIn("[REDACTED AWS KEY]", redacted)

    def test_redact_private_key_block(self):
        text = "-----BEGIN PRIVATE KEY-----\nabc\n-----END PRIVATE KEY-----"
        self.assertEqual(redact_secrets(text), "[REDACTED PRIVATE KEY]")

    def test_redact_uppercase_env_assignments(self):
        text = (
            'OPENAI_API_KEY = "sk-proj-abcdefghijklmnopqrstuvwxyz"\n'
            "DATABASE_PASSWORD: hunter2supersecret\n"
            'MY_APP_TOKEN = "abcdefghijklmnop1234"\n'
        )
        redacted = redact_secrets(text)
        self.assertNotIn("sk-proj-abcdefghijklmnopqrstuvwxyz", redacted)
        self.assertNotIn("hunter2supersecret", redacted)
        self.assertNotIn("abcdefghijklmnop1234", redacted)
        self.assertIn("OPENAI_API_KEY", redacted)
        self.assertIn("DATABASE_PASSWORD", redacted)
        self.assertIn("MY_APP_TOKEN", redacted)

    def test_redact_provider_keys_without_assignment(self):
        text = (
            "sk-" + "ant-api03-abcdefghijklmnopqrstuvwxyz "
            "xox" + "b-123456789012-abcdefghijklmnop "
            "AI" + "zaSyDUMMY1234567890abcdefghijklmnopqrstuvwxyz"
        )
        redacted = redact_secrets(text)
        for secret in (
            "sk-" + "ant-api03-abcdefghijklmnopqrstuvwxyz",
            "xox" + "b-123456789012-abcdefghijklmnop",
            "AI" + "zaSyDUMMY1234567890abcdefghijklmnopqrstuvwxyz",
        ):
            self.assertNotIn(secret, redacted)

    def test_find_secrets_reports_labels_without_values(self):
        text = 'OPENAI_API_KEY = "sk-proj-abcdefghijklmnopqrstuvwxyz"'
        labels = find_secrets(text)
        self.assertIn("openai_key", labels)
        self.assertNotIn("sk-proj-abcdefghijklmnopqrstuvwxyz", labels)
        self.assertEqual(find_secrets("nothing to see here"), [])

    def test_build_context_excludes_credential_files(self):
        (self.root / ".env").write_text(
            "OPENAI_API_KEY=sk-proj-abcdefghijklmnopqrstuvwxyz\n", encoding="utf-8"
        )
        pack = build_context(self.root)
        self.assertNotIn(".env", pack.files)
        self.assertNotIn("sk-proj-abcdefghijklmnopqrstuvwxyz", pack.text)

    def test_collect_files_skips_binaries_and_ignored_dirs(self):
        names = [p.relative_to(self.root).as_posix() for p in collect_files(self.root)]
        self.assertIn("app.py", names)
        self.assertIn("pkg/mod.py", names)
        self.assertNotIn("logo.png", names)
        self.assertNotIn("node_modules/huge.js", names)
        self.assertNotIn(".hidden/secret.py", names)

    def test_collect_files_include_exclude(self):
        names = [
            p.relative_to(self.root).as_posix()
            for p in collect_files(self.root, include=["*.py"], exclude=["pkg/*"])
        ]
        self.assertEqual(names, ["app.py"])

    def test_build_context_contains_tree_and_contents(self):
        pack = build_context(self.root)
        self.assertIn("# Repository context:", pack.text)
        self.assertIn("## File tree", pack.text)
        self.assertIn("- app.py", pack.text)
        self.assertIn("print('hello')", pack.text)
        self.assertIn("app.py", pack.files)
        self.assertEqual(pack.estimated_tokens, estimate_tokens(pack.text))

    def test_build_context_redacts_by_default(self):
        (self.root / "config.py").write_text('token = "supersecretvalue1234"\n', encoding="utf-8")
        pack = build_context(self.root)
        self.assertIn("[REDACTED]", pack.text)
        self.assertNotIn("supersecretvalue1234", pack.text)

    def test_build_context_can_disable_redaction(self):
        (self.root / "config.py").write_text('token = "supersecretvalue1234"\n', encoding="utf-8")
        pack = build_context(self.root, redact=False)
        self.assertIn("supersecretvalue1234", pack.text)

    def test_token_budget_truncates_and_reports_skipped(self):
        pack = build_context(self.root, max_tokens=40)
        self.assertTrue(pack.truncated)
        self.assertTrue(pack.skipped)
        self.assertLess(pack.estimated_tokens, 200)

    def test_small_budget_keeps_tree_but_no_files(self):
        pack = build_context(self.root, max_tokens=5)
        self.assertIn("## File tree", pack.text)
        self.assertEqual(pack.files, [])
        self.assertTrue(pack.truncated)

    def test_to_dict(self):
        data = build_context(self.root).to_dict()
        for key in ("root", "text", "files", "skipped", "estimated_tokens", "truncated"):
            self.assertIn(key, data)

    def test_invalid_root_raises(self):
        with self.assertRaises(NotADirectoryError):
            build_context(self.root / "missing")

    def test_invalid_budget_raises(self):
        with self.assertRaises(ValueError):
            build_context(self.root, max_tokens=0)

    def test_cli_prints_context(self):
        with patch("sys.stdout") as out:
            code = main([str(self.root)])
        self.assertEqual(code, 0)
        self.assertTrue(out.write.called)

    def test_cli_writes_file(self):
        target = self.root / "out.md"
        with patch("sys.stderr"):
            code = main([str(self.root), "--out", str(target)])
        self.assertEqual(code, 0)
        self.assertIn("# Repository context", target.read_text(encoding="utf-8"))

    def test_cli_json_output(self):
        target = self.root / "out.json"
        with patch("sys.stderr"):
            code = main([str(self.root), "--json", "--out", str(target)])
        self.assertEqual(code, 0)
        data = json.loads(target.read_text(encoding="utf-8"))
        self.assertIn("files", data)

    def test_cli_bad_path_returns_error_code(self):
        with patch("sys.stderr"):
            code = main([str(self.root / "missing")])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()

