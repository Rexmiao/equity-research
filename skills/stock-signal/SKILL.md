---
name: stock-signal
description: Multi-factor model view on a single US-listed stock or ETF versus SPY — gathers public data with numbered sources, runs four independent factor views (fundamentals, valuation, momentum, risk & catalysts), tallies their bullish / neutral / bearish votes with a fixed script, writes a cited research note in Chinese and/or English, and logs the call in a local ledger so its hit rate can be measured later. Use this whenever someone wants a structured model opinion on a ticker over a horizon — "is NVDA bullish or bearish", "run the factors on MU", "what's the model view on AMD for next month", "stock-signal NVDA", "看多还是看空", "给我一个模型观点", "这只股票信号怎么样" — and when they ask to settle or score past calls ("how did my signals do", "settle the ledger"). Produces research, not investment advice.
---

# stock-signal

Turn one ticker into a cited, multi-perspective **model view** relative to SPY, and keep a record of it so that over time the user can check whether these views are worth anything.

The output is deliberately modest. Language models are good at reading filings and arguing a case; they are not calibrated forecasters. A number like "82% confidence" written by a model is not a probability, and people read it as one. So this skill shows **how independent factor views voted and why**, never a made-up probability, and it logs every call so real hit rates can be measured later.

Here a **factor** means one judgment lens — fundamentals, valuation, momentum, or risk & catalysts — worked through by a model from the fact sheet. It is not a quantitative factor score from a factor model, and the note should not suggest otherwise.

## Inputs

Ask only for what is missing; use defaults otherwise.

| Input | Default | Notes |
| --- | --- | --- |
| Ticker | — (required) | US-listed stock or ETF. For other markets, say coverage may be thin. |
| Horizon | 20 trading days | Accept "1 month", "3 months", etc. Convert to trading days (~21 per month). |
| Thesis (optional) | none | A sentence to test, e.g. "HBM pricing keeps rising through 2027". |
| Samples per factor | 1 | 2–3 runs each brief several times; the script collapses them to one vote per factor and reports how often the samples agreed. |
| Output language | the user's language | `zh`, `en`, or `both`. |
| Output folder | `./stock-signal/` in the current working directory | Create it if it does not exist. Reports and `ledger.jsonl` go here. |

## Workflow

### 1. Build the fact sheet (the only thing factors see)

Write `<output>/<YYYY-MM-DD>_<TICKER>_facts.md`. Read `references/data-sources.md` for where to look and how to cite. Everything downstream depends on this page, so:

- Every figure gets a source id like `[S3]`, one outlet or document per id, and the source table gives URL, document, period and retrieval date.
- Label each figure as reported, guidance, market data, third-party, or your own calculation (with the formula).
- State fiscal periods exactly; many fiscal years differ from calendar years.
- **Check for material events since the last earnings report.** Read the company's recent filings (for US companies, every 8-K filed since the last 10-Q/10-K, plus the latest press releases). Leadership changes, guidance updates, investigations and deals often happen between earnings and later news coverage can be stale or wrong. When a company filing and a news story disagree, the filing wins; record both if it matters.
- Record **reference closes for the ticker and for SPY** on the same date (the latest close you can verify), with the source. If you cannot verify them, write "reference price unavailable"; the ledger entry will be logged as unsettleable rather than guessed.
- Include returns over 1, 3 and 12 months **for both the ticker and SPY**, distance from the 52-week high, and volatility if available, because every factor judges performance relative to SPY.
- If a source fails (403, paywall, unreadable PDF), say so in the fact sheet. Never fill gaps with remembered numbers; training data is stale.

Aim for about one page: latest results and guidance, material events since then, price action versus SPY, valuation with the price date, dated catalysts inside the horizon, and the few risks that matter.

### 2. Run four independent factors

Read `references/factor-briefs.md` for the four briefs and the JSON each returns.

Independence is the point; four copies of one opinion add nothing.

- If you can spawn subagents, give each factor **only** its brief, the fact sheet, the horizon and the optional thesis. Run them in parallel; repeat each brief `samples` times as separate agents (add `"sample": 1, 2, ...`).
- If you cannot, write each view in turn, re-reading only its brief and the fact sheet before each one, and say in the note that the factors ran in one session.

A factor that cannot reach a view from the facts returns `"view": "abstain"` with the reason. Abstaining is honest; a default "neutral" is not.

Save all factor outputs as one JSON array: `<output>/<YYYY-MM-DD>_<TICKER>_views.json`.

### 3. Tally with the script, not by judgment

Run `scripts/aggregate.py` (use `python3` or `py` if `python` is not on the path). One line, any shell:

`python <skill-dir>/scripts/aggregate.py <views.json> --ticker NVDA --horizon 20 --ref-date 2026-11-27 --ref-price 150.49 --spy-ref-price 650.12 --ref-source "Yahoo Finance daily close" --model <model id> --ledger <output>/ledger.jsonl`

`<skill-dir>` is the folder this SKILL.md is in. Add `--thesis "..."` if there is one. Omit the price arguments if the closes are unavailable; the call is still logged as unsettleable.

The script collapses samples, counts votes, assigns a label (Leaning bullish / Neutral / Leaning bearish / Split / Insufficient), prints `votes_text` for the report, and appends one ledger line with a settle-after date. Use its output verbatim; if it prints warnings (for example an unrecognised view), fix the views file and run it again before writing the note. The label must not drift toward whatever the writer finds persuasive, and the same views must always give the same label.

### 4. Write the note

Use `references/report-template.md`. Save `<output>/<YYYY-MM-DD>_<TICKER>_view.md` (Chinese, or the only language) and `..._view.en.md` (English) when writing both. Include the vote table, each factor's strongest cited points, what would change each view, key dates, sources, and the notice.

Words matter. Write "3 of 4 factors lean bullish versus SPY", not "buy". Show votes as counts, not decimals or percentages. No position sizes, price targets, or entry and exit levels. If the user asks "so should I buy it?", explain that this is a structured model opinion from public data, not personal advice, and point to the votes and the reasons.

### 5. Report back

Tell the user the label, the vote counts, the two or three reasons that drove it, the main risk, where the files are, and when the call can be settled.

## Settling past calls

1. Read `<output>/ledger.jsonl` and list entries whose `settle_after` date has passed.
2. For each, look up daily closes for the ticker and SPY from `settle_after` onward (a few days is enough) from a source you can cite, and save them as `prices.json` (shape at the top of `scripts/settle.py`). Start prices are already in the ledger.
3. Run `python <skill-dir>/scripts/settle.py <output>/ledger.jsonl prices.json`. It writes `settled.jsonl` next to the ledger and prints hits and misses versus SPY.
4. Report hits as a count with the sample size, and say plainly that a handful of calls proves nothing; dozens across different market conditions are needed before a hit rate means much.

## Sharing results publicly

A note made with this skill is a model opinion on a named stock. Before anyone posts one publicly, go through `references/publishing-checklist.md` with them.

## Where it runs, and cost

The ledger and scripts need a file system and Python, so the full workflow fits Claude Code or any environment with code execution and persistent files. In a chat without those, the skill can still produce the note, but the ledger will not persist; say so.

Inside Claude apps a run uses the user's plan allowance. Run as a standalone program through a model API, it is billed per token; a measured run is in `references/cost.md`, with estimates for other models and providers.
