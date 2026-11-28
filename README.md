# context-budget

**Zero-dependency CLI & GitHub Action that lints your AI agent instruction files (`CLAUDE.md`, `AGENTS.md`, `.cursorrules`, `.github/copilot-instructions.md`, `SKILL.md`) for token bloat — and fails CI before bloated prompts ruin your agent's context window.**

[![GitHub Action](https://img.shields.io/badge/GitHub%20Action-v1-6366f1.svg)](#1-line-github-action-setup)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-3776AB.svg)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/Dependencies-0-047857.svg)](#why-context-budget)

## Why `context-budget`?

Every coding team adds rules to `CLAUDE.md`, `AGENTS.md`, and `.cursorrules` over time. Nobody deletes them. Six weeks later, your AI coding agent burns 15,000+ tokens on contradictory boilerplate before reading a single line of code.

`context-budget` enforces hard per-file and total token ceilings in CI with **zero external dependencies** (pure Python stdlib — instant startup, no `tiktoken` downloads, no API keys).

## 1-Line GitHub Action Setup

Add `.github/workflows/context-budget.yml` to any repository:

```yaml
name: Context Budget
on: [pull_request]

jobs:
  lint-prompts:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: tapiwamakandigona/context-budget@v1
        with:
          max-total: 4000
          max-file: 2000
```

It automatically writes a clean Markdown breakdown table to your **GitHub Actions Job Summary** and fails the PR if any file or the total exceeds budget.

## Local CLI Usage

```bash
# Run directly with zero installation
python3 context_budget.py .

# Or install as a CLI
pip install git+https://github.com/tapiwamakandigona/context-budget.git
context-budget . --max-total 3500 --max-file 1800
```

Example output:

```text
FILE                              LINES   TOKENS    LIMIT  STATUS
-----------------------------------------------------------------
AGENTS.md                            42      610     2000  OK
CLAUDE.md                           118     1640     2000  WARN
.github/copilot-instructions.md     195     2310     2000  FAIL
-----------------------------------------------------------------
TOTAL: 4,560 / 4,000 tokens (114.0%) -> FAIL
```

## Optional `.contextbudget.json`

```json
{
  "max_total_tokens": 4000,
  "max_file_tokens": 2000,
  "warn_pct": 80,
  "patterns": ["CLAUDE.md", "AGENTS.md", ".cursorrules", "**/SKILL.md"]
}
```

## Companion Project

Built alongside [**subagent-toolkit**](https://github.com/tapiwamakandigona/subagent-toolkit) — a minimal single-agent harness powered by one ~1.6k-token protocol file.

## License

MIT — see [LICENSE](LICENSE).
