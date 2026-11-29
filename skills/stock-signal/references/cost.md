# What a run costs

## Inside Claude apps

In Claude Code (or another Claude app with code execution and files), a run uses the user's plan allowance; there is no separate per-run charge. A run is fairly heavy — dozens of model turns, mostly spent gathering and checking facts — so frequent use reaches plan limits sooner.

## As a standalone program (model API)

A program that calls a model API directly is billed per token by that provider, plus any web-search or fetch tool fees.

**Measured run** (NVDA, 2026-11-29, Claude Opus 5.5, one agent writing all four analysts, both languages): 39 model calls; about 2.86 million cached input tokens read, 0.29 million written to cache, 48 thousand output tokens. Most of the input is the growing conversation being re-sent on each call while facts are gathered, which is why prompt caching matters so much.

Cost of that same token profile at Anthropic list prices (as listed 2026-11-03; cache writes priced at 1.25× input for the 5-minute cache, cache reads as listed):

| Model | Input / output per 1M tokens | With prompt caching | Without caching | 100 tickers a day for 30 days (with caching) |
| --- | --- | --- | --- | --- |
| Claude Opus 5.5 | $4 / $20 | ≈ $3.0 per ticker | ≈ $13.6 | ≈ $8,900 |
| Claude Sonnet 5.5 | $2 / $10 | ≈ $1.5 | ≈ $6.8 | ≈ $4,500 |
| Claude Haiku 5.5 | $0.10 / $0.50 | ≈ $0.10 | ≈ $0.34 | ≈ $270 |

Notes:
- Cache read prices: Opus 5.5 $0.20 and Sonnet 5.5 $0.10 per 1M tokens as listed; for Haiku 5.5 the estimate assumes 10% of the input price.
- Haiku 5.5's price applies to prompts up to 100K tokens ($0.50 / $2.50 above that); this run's average prompt was about 80K.
- A smaller model will use a different number of turns and may produce weaker fact sheets; measure your own runs before relying on these numbers.
- Web search and fetch tools may be billed separately per use.
- The "100 tickers a day" column is a worst case with no reuse. Computing each ticker once a day and serving the saved result to every reader, or running overnight with batch processing (about half price), cuts it substantially.

## Other models

The steps are model-agnostic: the briefs are plain text and analysts return plain JSON, so a program can run them on any provider's model (OpenAI, Google, open-weight models and others). Prices differ by provider and change often; multiply that provider's current prices by the token profile above for a first estimate, then measure. Record the model id in the ledger so results from different models are not mixed when scoring.
