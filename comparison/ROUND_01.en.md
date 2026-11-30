# Round 1: forward test (line 1)

> **模型观点、未经验证、非投资建议 / Model view · unvalidated · not investment advice**

Published 2026-11-29 with the user's consent. Plan: `comparison/PLAN.md`. 中文：`ROUND_01.md`.

| Item | Value |
| --- | --- |
| Reference close | 2026-11-27 (day after Thanksgiving, half-day session) |
| Settle date | 2026-12-28 (20th NYSE trading day; Dec 25 closed) |
| Benchmark | SPY, reference close 728.32 |
| Universe | NVDA, AMD, MU, AVGO, SNDK, NBIS, GOOGL |
| Ledger | `signals/ledger.jsonl` (28 lines added this round; the 7 existing stock-signal lines unchanged) |
| Recorded | 2026-11-29 |

## 1. Reference close check

`prices.py --range 5y` was rerun on 2026-11-29 into `comparison/round_01/data/`. Each 2026-11-27 close was compared with the stock-signal ledger `ref_price` and with a moomoo read-only snapshot (`moomoo_quote_2026-11-29.json`):

| Ticker | Yahoo CSV close | Ledger ref_price | moomoo | Result |
| --- | --- | --- | --- | --- |
| NVDA | 150.49 | 150.49 | 150.49 | match |
| AMD | 424.54 | 424.54 | 424.54 | match |
| MU | 646.95 | 646.95 | 646.95 | match |
| AVGO | 312.34 | 312.34 | 312.34 | match |
| SNDK | (Yahoo bars from 11-20 on have no close) | 85.36 | 85.36 | merged CSV, see below |
| NBIS | 89.46 | 89.46 | 89.46 | match |
| GOOGL | 274.96 | 274.96 | 274.96 | match |
| SPY | 728.32 | 728.32 | 728.32 | match |

SNDK split 8:1 on 2026-11-20 and Yahoo's five post-split bars have no close (prices.py dropped them and warned). This round uses `SNDK_daily_merged.csv`: Yahoo (split-adjusted) through 11-19, moomoo read-only history-kline (forward-adjusted) for 11-20 to 11-27. The raw Yahoo file `SNDK_daily.csv` is kept unchanged. No price disagreed with the ledger, and no stock-signal line was edited.

## 2. Readings

| Ticker | stock-signal four-factor | Rule-based DCF | Factor rank | 1-month momentum | Always bullish |
| --- | --- | --- | --- | --- | --- |
| NVDA | neutral | bearish (−20.7%) | neutral (4th) | bearish (−24.23%) | bullish |
| AMD | neutral | bearish (−87.1%) | bearish (6th) | bearish (−19.71%) | bullish |
| MU | neutral | bearish (−50.0%) | neutral (3rd) | bearish (−25.42%) | bullish |
| AVGO | neutral | bearish (−33.2%) | bearish (7th) | neutral (−4.13%) | bullish |
| SNDK | neutral | no reading | bullish (1st) | bearish (−43.32%) | bullish |
| NBIS | bearish ("Leaning bearish") | no reading | bullish (2nd) | bearish (−42.65%) | bullish |
| GOOGL | neutral | no reading | neutral (5th) | neutral (+2.21%) | bullish |

In brackets: DCF value ÷ price − 1; rank out of 7; momentum = 20-trading-day return minus SPY's (SPY −5.33% over the same window).

### Supporting figures

Rule-based DCF (`dcf-auto v1`, base case):

| Ticker | Value per share under these assumptions | Close | WACC | Main flags |
| --- | --- | --- | --- | --- |
| NVDA | 119.34 | 150.49 | 16.02% | year-1 growth 83.38% clipped to 50%; latest XBRL quarter 2026-07-26 (Q3 FY27 is only in an 8-K; the 10-Q is not in XBRL yet); long-term investments not reported, counted as 0 |
| AMD | 54.92 | 424.54 | 16.86% | beta 2.572 clipped to 2.5; long-term marketable securities last reported 2014, counted as 0 |
| MU | 323.80 | 646.95 | 16.79% | TTM covers 371 days (53-week year); year-1 growth 256.33% clipped to 50% |
| AVGO | 208.57 | 312.34 | 11.72% | D&A = Depreciation + AmortizationOfIntangibleAssets, 7 quarters only; interest expense missing, cost of debt rf + 2% |

These are values under fixed rules, not fair values or targets. A DCF is a long-horizon valuation; it sits on the 20-day horizon only so it can be compared, and the gap is not expected to close in 20 days.

Factor rank (equal weights, RSI reversion mode, revenue growth, MAD winsorising) composites: SNDK 1.249, NBIS 0.584, MU 0.314, NVDA −0.108, GOOGL −0.251, AMD −0.751, AVGO −1.037. Inputs are the same as the existing 2026-11-29 factor-rank run; this round re-checked every quarter against a fresh sec.py summary, and revenue, net income and diluted shares all matched. NVDA's TTM includes Q3 FY27 from the 8-K press release; NBIS's TTM was built by hand from the 20-F and 6-Ks (`data/manual_filing_extracts.json`).

## 3. No readings and why

Only the rule-based DCF had "no reading", for 3 names. Each was logged as `reading: none` and is not settled:

| Ticker | Reason (from the script output; NBIS paraphrased) |
| --- | --- |
| SNDK | total debt (sec.py debt_total) not available at the latest quarter end 2026-10-02 |
| GOOGL | MarketableSecuritiesNoncurrent was reported for 2025-03-31 but not for the latest quarter end 2026-09-30 (the company may have moved the line to another concept) |
| NBIS | foreign private issuer (20-F / 6-K): no quarterly XBRL in companyfacts |

SNDK and NBIS ran with `--full-history` (the CSV starts at listing / resumption): SNDK listed by spin-off in February 2025; NBIS's Yahoo history starts at the 2024-10-21 resumption of trading, and earlier YNDX prices belong to the former Yandex business. Both ended in "no reading" because of missing fundamentals, not because of this choice.

No DCF reading was filled in by judgment.

## 4. Agreement and disagreement (before settlement)

Pairwise, on names where both methods gave a reading:

| Method A | Method B | n | Same | Opposite | One neutral |
| --- | --- | --- | --- | --- | --- |
| four-factor | DCF | 4 | 0 | 0 | 4 |
| four-factor | factor rank | 7 | 3 | 1 | 3 |
| four-factor | momentum | 7 | 3 | 0 | 4 |
| DCF | factor rank | 4 | 2 | 0 | 2 |
| DCF | momentum | 4 | 3 | 0 | 1 |
| factor rank | momentum | 7 | 2 | 2 | 3 |

Points:

- **Neutral share differs a lot.** Four-factor gave 6 of 7 neutral (85.7%), factor rank 42.9%, momentum 28.6%, DCF 0% (all 4 readings bearish). Four-factor gives almost no directional information so far.
- **AMD is the nearest to a bearish consensus:** DCF, rank and momentum bearish, four-factor neutral, nothing bullish apart from the always-bullish baseline.
- **The biggest split is SNDK and NBIS.** Factor rank puts them 1st and 2nd (bullish, mostly from revenue growth and the low-RSI reversion score); momentum is bearish on both (about −43% excess over 20 days), and four-factor is also bearish on NBIS. RSI reversion and the momentum baseline are opposed by construction after a sharp drop, so this round tests which of the two holds.
- **DCF and four-factor never agree:** all 4 DCF bearish calls are neutral in four-factor. DCF values sit below price for these high-growth, high-beta chip names largely because growth is clipped to 50% and WACC is 16–17%.
- **GOOGL** is neutral in every method that gave a reading, apart from the always-bullish baseline.
- Agreement with the always-bullish baseline only reflects how many bullish calls a method made; it says nothing about skill.

## 5. Ledger line counts (round 2026-11-27)

| source/module | Lines | Readings |
| --- | --- | --- |
| stock-signal/four-factor | 7 | neutral 6, bearish 1 |
| stock-playbook/factor-rank | 7 | bullish 2, neutral 3, bearish 2 |
| stock-playbook/dcf | 7 | bearish 4, no reading 3 |
| stock-playbook/baseline-momentum | 7 | neutral 2, bearish 5 |
| stock-playbook/baseline-bullish | 7 | bullish 7 |

35 lines in all, one per method per ticker, no duplicates. The 7 existing stock-signal lines are byte-for-byte as before the run. Scorable directional calls: 21 (9 bullish, 12 bearish); neutral 11; no reading 3.

## 6. Settlement

After the 2026-12-28 close, settle with `skills/stock-playbook/scripts/ledger.py settle`, then run `compare.py --settled` for hits/scored counts and the bullish-minus-bearish mean excess return. Do not use stock-signal's `settle.py`: it does not record the method, and compare.py refuses its settled lines.

## 7. Caveats

- **One round proves nothing.** Six of the seven names are AI semiconductor / AI infrastructure stocks and move together, so the 35 lines hold far fewer independent observations. The plan waits for about 6 rounds.
- **The round starts right after a sharp group decline.** Over the past 20 trading days 5 of 7 names lagged SPY by more than 5%, which forces momentum and RSI reversion into opposite calls. The result will mostly show whether this move continued or reversed, not the long-run skill of either method.
- **Horizon mismatch.** DCF, E/P and growth are quarter-to-year signals, scored here on 20 trading days only for comparability.
- **Data basis is not identical across methods.** In the rank, NVDA uses Q3 FY27 from the 8-K; the rule-based DCF uses XBRL only (through 2026-07-26) by rule. AVGO's Q4 FY26 is not out yet.
- **Small rank sample.** With 7 names, adding or dropping one can change the terciles.
- Factor-rank ledger lines store `spy_ref_price` as 728.3200073242188 (the raw CSV float), and their `ref_price` is the CSV float rounded to 6 decimals (e.g. NVDA 150.490005, NBIS 89.459999, MU 646.950012; SNDK 85.36). Stock-signal, DCF and baseline lines store 2 decimals (150.49, 728.32, ...). The gap is around 1e-7, changes no reading and has a negligible effect on settlement; the ledger was not edited.

## 8. Cost and time

Costs were not measured item by item this round. What is known:

- Prices, SEC data, DCF, ranking, baselines and compare are local scripts, each running in seconds, with no paid API (Yahoo public endpoint, data.sec.gov, moomoo read-only snapshot).
- The main cost is stock-signal four-factor: each name takes a full model research pass (search, filing reads, write-up). The 7 names were done in batches on 2026-11-29; tokens and time were not recorded. Next round should record them per name.
- The rank's NVDA and NBIS inputs need a manual read and transcription of the 8-K / 6-K, the only hand step among the script methods.

## Files

- Data: `comparison/round_01/data/` (price CSVs, sec.py summaries and companyfacts cache, rank input, moomoo snapshot, manual transcriptions)
- Rank result: `comparison/round_01/data/factor_rank_round01.json` / `.md`
- DCF: `comparison/round_01/dcf/<TICKER>_auto.json` / `.md`
- Baselines: `comparison/round_01/baselines.json` / `.md`
- Comparison: `comparison/round_01/compare.json` / `.md`

## Notice

Research and scenario analysis from public data. Not investment advice, not a recommendation to buy or sell, and not a price target. Backtests and scenarios are not forecasts.
