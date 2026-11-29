---
name: stock-playbook
description: Ten fixed analysis plays for US stocks, each with sourced data and a deterministic Python script. The plays are 10-K risk-factor diff with EBITDA scenarios, mean-reversion backtest with stop-loss and take-profit, ATR trailing stop, five-metric valuation comparison of two stocks, 5-year DCF with sensitivity and reverse DCF, multi-factor ranking (P/E, growth, RSI), rate-shock on small-cap cash flows, poor man's covered call (diagonal spread), supply-chain geopolitical risk map, and trading-journal review. Use this whenever someone asks for any of these, in any wording, including "what's new in the 10-K risk factors", "backtest a mean reversion strategy", "ATR trailing stop", "compare valuation of X and Y", "build a DCF", "rank these stocks", "how do higher rates hit small caps", "PMCC", "diagonal spread", "supply chain risk", "review my trades", "10-K 新风险", "回测均值回归", "追踪止损", "估值对比", "DCF 模型", "多因子排名", "加息影响", "穷人备兑", "供应链风险", "复盘交易日志". Produces research and scenarios, not investment advice; never places orders.
---

# stock-playbook

Ten plays for researching US stocks. Each play has:
- a module file in `references/`, which covers when to use it, its inputs, steps, pitfalls and output template;
- a script in `scripts/` that does the arithmetic, so the same inputs always give the same numbers.

The plays share one set of rules in `references/common.md`: sourced data only, labelled figures, scripts for arithmetic, and the same output sections and wording rules. **Read `references/common.md` first, then only the module file for the play you are running.**

This skill analyses and simulates. It does not give advice, set price targets or trade. For a single bullish / neutral / bearish model view on one ticker, the companion skill is `stock-signal`.

## Pick the play

| # | Module | Use it for | Module file | Script |
| --- | --- | --- | --- | --- |
| 1 | risk-diff | What changed in a 10-K's risk factors versus last year, and scenario ranges for the EBITDA impact of the new risks | `references/risk-diff.md` | `scripts/risk_diff.py` |
| 2 | mean-revert | Backtest a mean-reversion rule with stop-loss and take-profit, costs, and an out-of-sample test | `references/mean-revert.md` | `scripts/mean_revert.py` |
| 3 | atr-stop | Design and test an ATR-based trailing stop against no stop and a fixed stop | `references/atr-stop.md` | `scripts/atr_stop.py` |
| 4 | valuation-compare | Compare two stocks on five valuation metrics at the same price date, with context | `references/valuation-compare.md` | `scripts/valuation_compare.py` |
| 5 | dcf | Five-year DCF, a WACC × terminal-growth sensitivity table, and a reverse DCF | `references/dcf.md` | `scripts/dcf.py` |
| 6 | factor-rank | Rank a list of stocks on weighted P/E, growth and RSI factors | `references/factor-rank.md` | `scripts/factor_rank.py` |
| 7 | rate-shock | How higher interest rates change a (small-cap) company's interest bill and free cash flow | `references/rate-shock.md` | `scripts/rate_shock.py` |
| 8 | pmcc | Design a diagonal spread (poor man's covered call) from a real option chain | `references/pmcc.md` | `scripts/pmcc.py` |
| 9 | supply-chain | Map a company's suppliers and customers by country and score the geopolitical exposure | `references/supply-chain.md` | `scripts/supply_chain.py` |
| 10 | journal-review | Find what losing trades have in common in the user's own trade log | `references/journal-review.md` | `scripts/journal_review.py` |

Some scripts have subcommands; the module file shows the full command lines:
- `risk_diff.py`: `extract`, `diff`, `scenario`
- `dcf.py`: `value`, `cycle`, `beta`, `auto` (every input set by the fixed "dcf-auto v1" rules, for the method comparison)
- `valuation_compare.py`: `compare`, `build`, `splits`
- `pmcc.py`: `analyze`, `from-moomoo`
- `journal_review.py`: `review`, `synth`

If a request spans several plays, for example "compare MU and AMD, then build a DCF for the cheaper one", run them in order and keep one source table. If none fits, say so rather than forcing one.

Shared scripts:
- `scripts/prices.py` fetches daily OHLCV CSVs.
- `scripts/sec.py` reads SEC XBRL financials, with quarterly and TTM derivation.
- `scripts/ledger.py` logs directional readings (or "no reading" with the reason) and settles them versus SPY.
- `scripts/baselines.py` computes the two comparison baselines from price CSVs: `baseline-momentum` (20-day excess return versus SPY, ±5%) and `baseline-bullish` (always bullish), and can log them.
- `scripts/compare.py` compares methods in one ledger: readings, neutral share, pairwise agreement and, after settlement, hits with sample size and the bullish-minus-bearish excess return.

## Workflow

1. **Inputs.** Ask only for what is missing; each module file lists its required inputs and defaults.
   - Default output folder: `./stock-playbook/` in the current working directory.
   - Default language: the user's language, or both if they ask.
2. **Data.** Gather it per `references/common.md` §1, and save raw inputs, such as CSVs and JSON, under `<output>/data/` so a run can be repeated.
3. **Run the script.** Copy its output verbatim.
4. **Write the output** with the module's template and the shared sections (common.md §4).
5. **Check** (common.md §6), fix, then report back. The report gives the key result in two or three sentences, the main assumption it depends on, the biggest limit, and where the files are.

## Where it runs

The scripts need Python 3.9+ and the standard library; matplotlib is optional, for charts.
- **Claude Code or any environment with code execution and files:** everything works.
- **A plain chat without code execution:** the plays can still be reasoned through, but say that the numbers were not produced by the scripts and are less reliable.

Inside Claude apps a run uses the user's plan allowance. Run through the API, it is billed per token.
