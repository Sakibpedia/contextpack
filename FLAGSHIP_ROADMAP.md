# ContextPack family — flagship roadmap (90 days)

**Decision:** the ContextPack family (ContextPack + PocketRAG + AgentKit + FlowForge + PromptForge) is the flagship project.

**Date:** 2026-11-29

## What "success" means here

"Thousands of daily users" is not a controllable target — it is an outcome that follows from a real problem, good distribution and sustained maintenance. Promising it would be a vanity metric, not a plan. The targets below are things we can actually measure and act on.

| Metric | 90-day target | How measured | Caveat |
|---|---|---|---|
| Installs | 500 cumulative PyPI downloads | PyPI download stats | Downloads ≠ active users; proxy only |
| Weekly active usage | 50 users/week (self-reported + issue activity) | GitHub Discussions, issues, direct reports | No telemetry; opt-in signals only |
| Outside contributors | 3 merged PRs from people other than the maintainer | Git history | Stronger signal than stars |
| Evidence | 1 reproducible benchmark report committed to the repo | `python -m benchmarks` + checked-in results | Must state limitations honestly |
| Distribution | Works from a clean `pip install` in one command on 3.10/3.11/3.12 | CI job | Table stakes for a CLI tool |

**Non-goals:** no hosted service, no API key requirement, no model training, no vendored code, no promise of mass daily usage.

## Current state (verified in this workspace)

- Five standard-library-only engines: `contextpack` (23), `pocket-rag` (16), `agentkit` (22), `flowforge` (21), `promptforge` (25). **107 tests, all passing.**
- CI runs all five suites on Python 3.10–3.12 plus a CLI smoke test.
- Not published on PyPI — README still says "install from source for now".
- No MCP server, no benchmark harness, no CONTRIBUTING guide.
- Redaction had a real gap: uppercase env names (`OPENAI_API_KEY`, `DATABASE_PASSWORD`) and provider-specific keys were not detected. Fixed in Milestone 0 below.

## Milestone 0 — make the safety claim true ✅ DONE

The flagship's core promise is "with secrets redacted". That promise was only half-true.

- `redact_secrets` now covers prefixed assignment names (`OPENAI_API_KEY`, `MY_APP_TOKEN`, `DATABASE_PASSWORD`), OpenAI `sk-…`, Google `AIza…`, Slack `xox…`, Stripe `sk_live_…` and JWTs, in addition to the existing GitHub/AWS/PEM/lowercase-assignment patterns.
- Added `find_secrets(text)` — returns detection labels without exposing values, for reporting and benchmarks.
- Credential files (`.env`, `.npmrc`, `.netrc`, `id_rsa`) are now **explicitly** excluded. Previously `.env` was skipped only by accident because dotfiles have no suffix; that was fragile.
- 4 new tests. All 107 tests pass.

**Known limitation, documented for honesty:** regex redaction can produce false positives on code such as `token = os.environ.get("TOKEN")`, and cannot guarantee detection of every possible secret format. It is a safety net, not a security boundary. This must be stated in the README before publishing.

## Milestone 1 — distribution (days 1–14)

Goal: `pip install contextpack` works and the README stops telling people to clone.

- Decide package layout: keep the five engines as one distribution with five console scripts, or publish separately. Recommendation: **one distribution now**, five entry points, to reduce maintenance; split only if a sub-tool gains independent traction.
- Add a clean-venv CI job that installs the built wheel and runs each CLI's `--help`.
- Bump version, add `CHANGELOG.md`, publish to TestPyPI first, then PyPI.
- Rewrite the install section of `README.md`.

**Exit criteria:** a fresh machine can install and run `contextpack`, `pocket-rag`, `agentkit`, `flowforge` and `promptforge` with one `pip install`.

## Milestone 2 — MCP server (days 15–35)

Goal: meet developers where they already work, instead of asking them to switch tools.

- Add `contextpack mcp` — a stdio JSON-RPC server implementing `initialize`, `tools/list` and `tools/call`.
- Expose tools: `pack_repository` (repo → bundle), `find_secrets` (report only), `rag_index` + `rag_ask` (PocketRAG), `run_workflow` (FlowForge), `lint_prompt` (PromptForge).
- Keep it dependency-free: hand-roll the small JSON-RPC framing over stdin/stdout.
- Add copy-paste configuration snippets for Claude Desktop, Cursor and VS Code.
- Tests for request parsing, tool dispatch, error responses and unknown tools. No network calls.

**Exit criteria:** the server passes 10+ tests and is confirmed working in at least one real MCP host; docs contain a config users can paste without edits.

## Milestone 3 — evidence (days 36–55)

Goal: give people a factual reason to trust and adopt the tool.

- Create `benchmarks/` with a reproducible harness (no third-party deps):
  - token savings versus naive full-repository concatenation,
  - redaction recall on a **labelled fixture corpus** of synthetic credentials (no real secrets),
  - runtime on repositories of 100 / 1,000 / 10,000 files.
- Commit the generated results and the exact command to regenerate them.
- Publish a short `BENCHMARKS.md` that states limitations prominently, including regex false positives.

**Exit criteria:** `python -m benchmarks` completes in < 60s on CI and its output matches the committed report.

## Milestone 4 — onboarding and outside contributors (days 56–75)

Goal: turn the 3 outside-contributor metric from hope into a pipeline.

- Three real-world worked examples (a small Python repo, a TypeScript repo, a docs-heavy repo) with before/after context bundles.
- `CONTRIBUTING.md`, issue templates and 5 clearly scoped `good first issue` items.
- Respond to every issue within 72 hours — responsiveness is the constraint we control.

**Exit criteria:** 3 merged PRs from outside contributors, or 5 active discussions with reproducible reports.

## Milestone 5 — feedback loop (days 76–90)

- GitHub Discussions category for usage reports; no telemetry, by design.
- Record the baseline numbers from the metric table and publish a short retrospective: what worked, what didn't, what to cut.
- Decide, from evidence, whether to split the four engines into separate packages.

**Exit criteria:** a published 90-day retrospective with real numbers, including the ones that disappointed.

## Risks

- **Niche market.** Repo-to-LLM context is a real pain but a narrow one. If adoption stalls after Milestone 3, the honest move is to narrow further (e.g. "safe context for code review") rather than add features.
- **Redaction precision.** False positives erode trust. The benchmark must measure them, not hide them.
- **Distribution dependency.** An MCP server only helps if people use MCP-capable hosts. Track that assumption explicitly.
- **Maintenance load.** Five engines in one repo is already a lot. Any new feature must have tests and a named owner.
