import json
import tempfile
import unittest
from pathlib import Path

from context_budget import (
    discover_files,
    estimate_tokens,
    evaluate_budget,
    format_markdown,
    format_table,
    main,
)


class ContextBudgetTests(unittest.TestCase):
    def test_estimate_tokens_empty_and_prose(self):
        self.assertEqual(estimate_tokens(""), 0)
        tokens = estimate_tokens("Keep CLAUDE.md concise and focused on project conventions.")
        self.assertGreaterEqual(tokens, 8)
        self.assertLessEqual(tokens, 20)

    def test_discover_and_pass_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "CLAUDE.md").write_text("# Rules\n- Run tests before commit.\n", encoding="utf-8")
            (p / "AGENTS.md").write_text("# Agents\n- Keep diffs minimal.\n", encoding="utf-8")
            (p / "node_modules").mkdir()
            (p / "node_modules" / "CLAUDE.md").write_text("ignored " * 500, encoding="utf-8")

            found = discover_files(p)
            self.assertEqual([f.name for f in found], ["AGENTS.md", "CLAUDE.md"])

            report = evaluate_budget(p, max_total_tokens=500, max_file_tokens=200)
            self.assertTrue(report.passed)
            self.assertEqual(len(report.files), 2)
            self.assertIn("PASS", format_table(report))
            self.assertIn("PASS", format_markdown(report))

    def test_fail_on_per_file_and_total_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "CLAUDE.md").write_text("word " * 600, encoding="utf-8")
            report = evaluate_budget(p, max_total_tokens=500, max_file_tokens=200)
            self.assertFalse(report.passed)
            self.assertEqual(report.files[0].status, "fail")
            self.assertEqual(main([tmp, "--max-total", "500", "--max-file", "200"]), 1)

    def test_config_file_support(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "CUSTOM.md").write_text("short prompt", encoding="utf-8")
            (p / ".contextbudget.json").write_text(
                json.dumps({"max_total_tokens": 100, "max_file_tokens": 50, "patterns": ["CUSTOM.md"]}),
                encoding="utf-8",
            )
            self.assertEqual(main([tmp, "--format", "json"]), 0)


if __name__ == "__main__":
    unittest.main()
