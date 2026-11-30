# Backtest: the factor-rank rule versus SPY, 2012-01 to 2026-11

> **模型观点、未经验证、非投资建议 / Model view · unvalidated · not investment advice**

Label: **Backtest** (a simulated historical result). Line 2 of `comparison/PLAN.md`. Local research record; not for publication.

**What was asked:** Run the fixed factor-rank rule (E/P, TTM revenue growth, RSI(14), equal weights; top third bullish, bottom third bearish) every 20 NYSE trading days on point-in-time data, score each call by its excess return over SPY in the next 20 trading days, and run the one-month momentum baseline on the same dates. Two universes: the plan's 7 names (A) and 34 large US tech names (B).

Script: `skills/stock-playbook/scripts/factor_backtest.py` (standard library; ranking is `factor_rank.run()` unchanged). Data, universe files and full results (including the per-rebalance tables, 187 rows each) are in `comparison/backtest_data/` (kept local, not in the public repository):
- `universe_A.json`, `universe_B.json`, `exclusions.json`
- `companyfacts/` (SEC XBRL caches), `prices/` (Yahoo daily CSVs and splits files)
- `results/*.json` and `results/*.md`

All numbers below are from the rerun after review (2026-11-29); see "Revisions after review" at the end.

## Result in short

- **Universe B (34 names, 187 rebalances, 2012-01-03 to 2026-10-20):** factor-rank made 1820 hits out of 3778 directional calls. The bullish third averaged +1.25% over SPY per 20 days and the bearish third +1.51%. The mean per-rebalance spread (bullish minus bearish) was **-0.27%**, t = -0.78. From 2018 on, the spread was -0.11% (t = -0.22, 111 rebalances). The rule did not separate winners from losers, and its sign was slightly wrong.
- **Universe A (7 names; NBIS on RSI only):** under the live rule (at least 6 names ranked), factor-rank could only run from 2024-11-18, once NBIS had enough price history for an RSI: 25 rebalances, 48 hits out of 100, spread **-7.57%**, t = -1.78. With the minimum lowered to 5 names (k = 1 bullish and 1 bearish until NBIS lists, then k = 2), it covers all 187 dates: 192 hits out of 424, spread **-2.21%**, t = **-2.06**. The bearish names beat the bullish ones on average.
- **Baseline-momentum:** also no edge. In B: 1385 hits out of 2753, spread +0.03%, t = 0.04. In A: 278 hits out of 539, spread +0.74%, t = 0.46, on only 78 dates that had both a bullish and a bearish name.
- **Hit-rate yardstick (baseline-bullish):** 3220 out of 6013 name-periods in B beat SPY (53.6%); in A, 543 out of 983 (55.2%). The factor-rank bullish calls did hardly better than "everything bullish": +1.25% versus +1.11% on average in B.

In B no t-stat reaches the usual ±2. In A, the 5-name variant reaches -2.06 (-2.03 from 2018), and it points the wrong way: in this universe the rule's bearish picks did better than its bullish picks. That variant departs from the live rule, puts one or two names in each tail, and is one of several runs reported here, so it is weak evidence of a reversed signal, not evidence of a working one.

## Results: universe B (34 names)

Copied from `results/B_default.md`:

Backtest. Universe: NVDA, AMD, MU, AVGO, SNDK, GOOGL, AAPL, MSFT, AMZN, META, ORCL, CRM, ADBE, INTC, QCOM, TXN, AMAT, LRCX, KLAC, ADI, MRVL, NXPI, ON, MCHP, CSCO, IBM, NOW, INTU, PANW, CDNS, SNPS, WDC, STX, NBIS. Rebalances: 187 (2012-01-03 to 2026-10-20, last forward close 2026-11-17), every 20 trading days, horizon 20 trading days vs SPY. factor-rank: weights value 1 / growth 1 / rsi 1, RSI reversion, winsor mad, min names 6, min factors 1; factor-rank made calls on 187 dates (2012-01-03 to 2026-10-20).

| Method | Dates with calls | Hits / scored | Neutral | Bullish n | Mean excess bullish | Bearish n | Mean excess bearish | Spread dates | Mean spread | t-stat |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| factor-rank | 187 | 1820 / 3778 | 2231 | 1889 | +1.25% | 1889 | +1.51% | 187 | -0.27% | -0.78 |
| baseline-momentum | 187 | 1385 / 2753 | 3255 | 1535 | +1.52% | 1218 | +1.27% | 174 | +0.03% | 0.04 |
| baseline-bullish | 187 | 3220 / 6013 | 0 | 6013 | +1.11% | 0 | n/a | 0 | n/a | n/a |

By year, factor-rank:

| Year | Dates with calls | Hits / scored | Mean excess bullish | Mean excess bearish | Spread dates | Mean spread | t-stat |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2012 | 13 | 124 / 248 | +0.81% | +0.15% | 13 | +0.67% | 0.68 |
| 2013 | 13 | 130 / 260 | +0.62% | +1.62% | 13 | -1.00% | -1.23 |
| 2014 | 12 | 134 / 240 | +1.24% | +0.39% | 12 | +0.85% | 1.31 |
| 2015 | 13 | 118 / 260 | -0.74% | +1.43% | 13 | -2.17% | -2.12 |
| 2016 | 12 | 121 / 240 | +1.34% | +3.51% | 12 | -2.17% | -1.51 |
| 2017 | 13 | 127 / 260 | +2.16% | +1.36% | 13 | +0.80% | 0.77 |
| 2018 | 12 | 95 / 240 | -1.03% | +1.13% | 12 | -2.16% | -1.93 |
| 2019 | 13 | 119 / 260 | +1.98% | +2.36% | 13 | -0.38% | -0.37 |
| 2020 | 13 | 120 / 260 | +3.28% | +2.48% | 13 | +0.80% | 0.77 |
| 2021 | 12 | 119 / 240 | +1.91% | +0.32% | 12 | +1.59% | 1.20 |
| 2022 | 13 | 121 / 260 | -0.76% | -0.60% | 13 | -0.15% | -0.10 |
| 2023 | 12 | 107 / 240 | +1.73% | +2.73% | 12 | -1.00% | -1.22 |
| 2024 | 13 | 131 / 264 | +0.65% | +0.16% | 13 | +0.46% | 0.54 |
| 2025 | 12 | 143 / 264 | +4.09% | +1.61% | 12 | +2.48% | 2.09 |
| 2026 | 11 | 111 / 242 | +1.31% | +4.26% | 11 | -2.96% | -0.83 |

By year, baseline-momentum:

| Year | Dates with calls | Hits / scored | Mean excess bullish | Mean excess bearish | Spread dates | Mean spread | t-stat |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2012 | 13 | 86 / 170 | +0.93% | -0.38% | 11 | +2.21% | 0.75 |
| 2013 | 13 | 86 / 170 | +1.99% | +1.95% | 12 | -1.07% | -0.66 |
| 2014 | 12 | 70 / 137 | +0.95% | +0.97% | 12 | +0.16% | 0.11 |
| 2015 | 13 | 82 / 158 | -0.09% | -1.39% | 12 | +1.41% | 1.50 |
| 2016 | 12 | 78 / 161 | +1.84% | +3.91% | 11 | -0.16% | -0.06 |
| 2017 | 13 | 80 / 165 | +0.89% | +2.76% | 11 | -1.20% | -1.06 |
| 2018 | 12 | 84 / 148 | +0.26% | -0.42% | 11 | +1.13% | 0.60 |
| 2019 | 13 | 80 / 173 | +0.25% | +2.41% | 12 | -1.43% | -1.17 |
| 2020 | 13 | 98 / 202 | +1.71% | +3.56% | 13 | -0.94% | -0.77 |
| 2021 | 12 | 81 / 171 | +0.50% | +2.47% | 12 | -0.44% | -0.20 |
| 2022 | 13 | 94 / 210 | -2.14% | +0.61% | 12 | -3.22% | -2.06 |
| 2023 | 12 | 84 / 173 | +1.91% | +4.38% | 10 | -2.29% | -2.46 |
| 2024 | 13 | 114 / 220 | +0.87% | +0.62% | 13 | -0.08% | -0.13 |
| 2025 | 12 | 123 / 236 | +3.63% | +2.68% | 11 | +0.51% | 0.24 |
| 2026 | 11 | 145 / 259 | +5.52% | -0.92% | 11 | +6.21% | 1.04 |

The year signs flip back and forth. The factor-rank spread is positive in 7 of 15 years, and only two single years pass |t| = 2: 2015 (-2.12) and 2025 (+2.09), with opposite signs. With 15 yearly t-stats, one or two crossing ±2 by chance is expected.

### Robustness (universe B, factor-rank summary row; other settings as above)

| Check | Hits / scored | Mean excess bullish | Mean excess bearish | Mean spread | t-stat | File |
| --- | --- | --- | --- | --- | --- | --- |
| Base case | 1820 / 3778 | +1.25% | +1.51% | -0.27% | -0.78 | `B_default.md` |
| Names need all 3 factors (`--min-factors 3`) | 1780 / 3696 | +1.18% | +1.48% | -0.30% | -0.84 | `B_allfactors.md` |
| RSI mode = momentum | 1847 / 3778 | +1.17% | +1.52% | -0.37% | -1.21 | `B_rsimomentum.md` |
| Sub-period 2018-01 onward (111 rebalances; computed from `B_default.json` with the script's `summarise`) | 1066 / 2270 | +1.48% | +1.59% | -0.11% | -0.22 | — |

## Results: universe A (NVDA, AMD, MU, AVGO, SNDK, GOOGL, NBIS)

NBIS has prices only from 2024-10-21 and no 10-Q/10-K facts, so it is ranked on RSI alone, as the live module ranks a name with a price and no fundamentals (see Data coverage). Copied from `results/A_default.md`, which uses the live rule (at least 6 ranked names):

| Method | Dates with calls | Hits / scored | Neutral | Bullish n | Mean excess bullish | Bearish n | Mean excess bearish | Spread dates | Mean spread | t-stat |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| factor-rank | 25 | 48 / 100 | 71 | 50 | +5.17% | 50 | +12.74% | 25 | -7.57% | -1.78 |
| baseline-momentum | 187 | 278 / 539 | 442 | 320 | +4.13% | 219 | +2.17% | 78 | +0.74% | 0.46 |
| baseline-bullish | 187 | 543 / 983 | 0 | 983 | +2.82% | 0 | n/a | 0 | n/a | n/a |

factor-rank made calls on 25 dates (2024-11-18 to 2026-10-20): 2024 had 2 dates, 5 hits out of 8, spread -4.96% (t -0.23); 2025 had 12 dates, 22 hits out of 48, spread -6.44% (t -1.34); 2026 had 11 dates, 21 hits out of 44, spread -9.28% (t -1.17). Before 2024-11-18 at most 5 names could be ranked (NBIS first trades on 2024-10-21 and has no RSI on that date; SNDK lists on 2025-02-13), so the live rule made no calls. With 6 or 7 names, k = 2.

To use the full history, the minimum was lowered to 5 names (`--min-names 5`; with 5 names k = 1). This departs from the live rule. Copied from `results/A_min5.md`:

| Method | Dates with calls | Hits / scored | Neutral | Bullish n | Mean excess bullish | Bearish n | Mean excess bearish | Spread dates | Mean spread | t-stat |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| factor-rank | 187 | 192 / 424 | 557 | 212 | +2.46% | 212 | +5.30% | 187 | -2.21% | -2.06 |
| baseline-momentum | 187 | 278 / 539 | 442 | 320 | +4.13% | 219 | +2.17% | 78 | +0.74% | 0.46 |
| baseline-bullish | 187 | 543 / 983 | 0 | 983 | +2.82% | 0 | n/a | 0 | n/a | n/a |

By year, factor-rank (`--min-names 5`):

| Year | Dates with calls | Hits / scored | Mean excess bullish | Mean excess bearish | Spread dates | Mean spread | t-stat |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2012 | 13 | 13 / 26 | +1.20% | +0.16% | 13 | +1.03% | 0.53 |
| 2013 | 13 | 13 / 26 | +2.85% | +1.59% | 13 | +1.26% | 0.32 |
| 2014 | 12 | 12 / 24 | +2.13% | +2.16% | 12 | -0.03% | -0.01 |
| 2015 | 13 | 11 / 26 | -4.89% | +1.12% | 13 | -6.01% | -1.41 |
| 2016 | 12 | 9 / 24 | +0.56% | +13.66% | 12 | -13.10% | -2.46 |
| 2017 | 13 | 11 / 26 | +6.66% | -1.27% | 13 | +7.93% | 1.88 |
| 2018 | 12 | 11 / 24 | -0.59% | +1.32% | 12 | -1.91% | -0.41 |
| 2019 | 13 | 14 / 26 | +3.81% | +1.14% | 13 | +2.67% | 0.88 |
| 2020 | 13 | 8 / 26 | +0.60% | +6.76% | 13 | -6.16% | -2.72 |
| 2021 | 12 | 8 / 24 | -1.94% | +1.84% | 12 | -3.78% | -1.79 |
| 2022 | 13 | 12 / 26 | +0.33% | +0.25% | 13 | +0.07% | 0.02 |
| 2023 | 12 | 10 / 24 | +4.67% | +9.65% | 12 | -4.98% | -2.29 |
| 2024 | 13 | 17 / 30 | +6.50% | +4.38% | 13 | +3.21% | 0.68 |
| 2025 | 12 | 22 / 48 | +6.29% | +12.72% | 12 | -6.44% | -1.34 |
| 2026 | 11 | 21 / 44 | +3.55% | +12.83% | 11 | -9.28% | -1.17 |

By year, baseline-momentum (universe A; identical in both runs):

| Year | Dates with calls | Hits / scored | Mean excess bullish | Mean excess bearish | Spread dates | Mean spread | t-stat |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2012 | 13 | 19 / 38 | +0.97% | -2.35% | 7 | +4.53% | 1.13 |
| 2013 | 13 | 16 / 32 | +2.06% | +9.17% | 6 | +1.39% | 0.44 |
| 2014 | 12 | 15 / 30 | +0.92% | +0.76% | 7 | +1.48% | 0.33 |
| 2015 | 13 | 21 / 37 | +1.44% | -3.40% | 9 | +6.02% | 2.00 |
| 2016 | 12 | 20 / 34 | +6.12% | +9.46% | 3 | -12.75% | -1.01 |
| 2017 | 13 | 20 / 36 | +0.53% | +6.17% | 4 | -3.52% | -0.59 |
| 2018 | 12 | 14 / 24 | +5.57% | -2.26% | 3 | +13.90% | 0.93 |
| 2019 | 13 | 10 / 27 | -0.99% | +1.13% | 4 | -3.64% | -1.06 |
| 2020 | 13 | 20 / 36 | +4.30% | +2.90% | 7 | +1.74% | 0.90 |
| 2021 | 12 | 14 / 26 | +1.88% | -1.53% | 4 | +0.91% | 0.49 |
| 2022 | 13 | 17 / 40 | -3.88% | +1.85% | 6 | -6.41% | -1.54 |
| 2023 | 12 | 14 / 28 | +5.26% | +3.08% | 1 | +14.93% | n/a |
| 2024 | 13 | 22 / 44 | +4.07% | +6.86% | 7 | +0.21% | 0.06 |
| 2025 | 12 | 28 / 53 | +8.27% | +6.70% | 5 | -8.47% | -0.84 |
| 2026 | 11 | 28 / 54 | +12.64% | +0.70% | 5 | +5.46% | 0.35 |

Robustness, universe A, `--min-names 5` with RSI mode = momentum (`A_min5_rsimomentum.md`): 219 hits out of 424, bullish +2.28%, bearish +3.37%, spread -0.45%, t -0.42. Much of the negative spread in the base case comes from the RSI-reversion leg. In this group of strongly trending stocks, a high RSI (overbought) was not followed by underperformance.

From 2018 on (`A_min5.json`, 111 rebalances), factor-rank made 123 hits out of 272, with a spread of -2.79% (t -2.03).

## Data coverage

| Item | Value |
| --- | --- |
| Rebalance dates | 187: first 2012-01-03, last 2026-10-20 (its 20-day window ends 2026-11-17); every 20 SPY trading rows |
| Price window | Yahoo daily closes 2010-01-04 to 2026-11-27 (SNDK to 2026-11-19), split-adjusted, not dividend-adjusted. No ticker CSV lacks an SPY session in its own date range |
| Facts | SEC XBRL companyfacts, retrieved 2026-11-29; only 10-Q, 10-K and their amendments; point in time by the `filed` date (filed before the rebalance day) |
| Universe B | 34 names: NVDA, AMD, MU, AVGO, SNDK, GOOGL, AAPL, MSFT, AMZN, META, ORCL, CRM, ADBE, INTC, QCOM, TXN, AMAT, LRCX, KLAC, ADI, MRVL, NXPI, ON, MCHP, CSCO, IBM, NOW, INTU, PANW, CDNS, SNPS, WDC, STX, NBIS. 30.5 names had a price on average in 2012, 32 from 2013, 33 from 2024-10-21 and 34 from 2025-02-13 |
| Universe A | 7 names: NVDA, AMD, MU, AVGO, SNDK, GOOGL, NBIS |
| Excluded | None |
| Partial coverage (the name stays; on dates where a factor is missing, the composite renormalises its weights, as the live module does) | NBIS (Nebius Group N.V., CIK 1513845): files 20-F/6-K, so it has no 10-Q/10-K facts; value and growth are missing on all 26 dates it has a price (from 2024-10-21), and it is ranked on RSI alone. NXPI: 20-F until 2019, first 10-Q 2019-10-29, so value is missing on 103 dates and growth on 108. GOOGL: value missing on 26 dates (per-class EPS tagging). ORCL: value missing on 16. ON: growth missing on 18 dates (2013-03 to 2014-07) and value on 5 (2013-03 to 2013-07); the cause was not traced. NVDA: growth missing on 2 dates (2012-03, 2012-04). PANW, NOW, META: from their 2012 IPOs. MRVL: late filings in 2015-2016 left a stale TTM on 9 dates. SNDK: from 2025-02-13, with value missing on 7 dates and growth on 10. IBM: complete; its 2010-11 10-Ks tag the fiscal year from Dec 31 while the 9M YTD starts Jan 1, and the script snaps that 1-day slip so Q4 can be derived |
| Predecessor CIKs merged | GOOGL + Google Inc. (1288776); AVGO + Broadcom Ltd (1649338) + Avago Technologies (1441634); MRVL + Marvell Technology Group (1058057) |
| Missing names per date | Universe B averaged 7.2 names missing at least one item in 2012, 5.4 in 2013, 3.0-4.6 in 2014-2019, 2.5 in 2020, 2.0 in 2021-2024, 1.9 in 2025 and 1.0 in 2026. NBIS adds 1 on every date (no price before 2024-10-21, no fundamentals after). The per-date count is the "Missing" column of the per-rebalance tables |

## Assumptions

| Assumption | Value | Set by |
| --- | --- | --- |
| Rule, weights, winsorising | factor_rank.py defaults: E/P, TTM revenue y/y, RSI(14) reversion; equal weights; MAD winsorising; k = n // 3 | Plan (live module defaults) |
| Universe membership | A name with a price is ranked on whatever factors it has (at least 1), as in the live module; no name is dropped for lacking fundamentals | Plan (live module behaviour) |
| EPS | Sum of 4 quarters of net income / latest-quarter weighted diluted shares. For a Q4, the fiscal-year diluted count is used. Without a diluted count, the basic-and-diluted count is used, then net income / diluted EPS (GOOGL) | Me (to match the live definition from XBRL alone) |
| Point in time | A fact is usable on day D only if `filed` < D (filed on D-1 or earlier). A filing dated D can be accepted after D's close, so it is first used on the next rebalance. The rank uses the close on D | Plan / me |
| Fiscal-year start slip | A YTD or fiscal-year fact whose start is 1-3 days off its 9M partner's start is snapped to it so Q4 = FY - 9M can be derived (IBM 2010-11). The value is not changed | Me |
| Staleness | A TTM whose last quarter ended more than 200 days before D counts as missing | Me |
| Revenue concept | The sec.py candidate list, merged at the filed-value level (the concept with the newest data first). `SalesRevenueGoodsNet` and `SalesRevenueServicesNet` fill only periods with no total-revenue tag (CRM, WDC before 2018) | Me |
| Splits | Shares are multiplied by the splits dated after their `filed` date, from Yahoo's splits file. Yahoo also books the IBM (2021) and WDC (2025) spin-offs as "splits" | Me |
| Minimum names | 6 ranked names for any calls (live logging rule). Universe A was also run with 5 | Plan / me |
| Momentum baseline | 20-day trailing excess over SPY, rounded to 10 decimals: above +5% bullish, below -5% bearish. No reading unless the ticker has a close on every one of the last 21 SPY sessions (as live `baselines.py`) | Plan |
| Horizon and scoring | 20 SPY trading rows. Excess = stock return - SPY return, on closes. A hit is excess > 0 for bullish or < 0 for bearish | Plan |
| t-stat | Mean of per-rebalance spreads / (sample std / √n). Holding period = rebalance interval, so the windows do not overlap | Plan |

## What this does not tell you

- **Survivorship bias.** Both universes were picked in 2026, from names that are large and well known today. Names that shrank, were acquired or were delisted after 2012 (for example Xilinx, Maxim or Twitter) are missing. That biases the "everything bullish" baseline upwards (B +1.11% and A +2.82% per 20 days). It may also bias the spreads, in a direction that is not known.
- **Universe A is tiny.** Seven names, with NBIS only from 2024-10 (and on RSI alone) and SNDK only from 2025. The live rule (6 names) yields 25 dates. The 5-name run departs from the live rule and puts one name in each tail before 2024-10, so a single stock decides each date's spread. With 25 dates, the -7.57% spread is driven by a few large moves. SNDK was bearish on 11 dates and still averaged +31.1% over SPY (best window +139.9%). NBIS was bearish on 9 dates and averaged +16.0%. AMD was bearish on 11 dates and averaged +9.0%. On the bullish side, MU averaged +15.9% over 13 dates.
- **One regime.** The names are highly correlated, and 2012-2026 was dominated by mega-cap tech and semiconductor rallies. The many calls are not independent: within one date they share the market move, and the t-stat over dates is the right unit. Even so, 187 dates is about 15 years of one sector.
- **Several runs.** Eight factor-rank summary rows are reported (two universes, variants and sub-periods). One |t| just above 2 among them, in the smallest universe and a non-live variant, is within what chance produces.
- **Limits of XBRL derivation.** Concept switches, per-class EPS (GOOGL), custom tags, the 53-week years of some fiscal calendars and Q4 derivations (FY minus 9M) are all mechanical. There is no 8-K earnings data, so between a results release and the 10-Q (often 1-4 weeks) the backtest uses the older quarter. The live module would use the press release. Spin-offs that Yahoo records as splits distort the share adjustment for one filing window.
- **GAAP net income** includes one-off gains and charges (tax reform in 2017-2018, acquisition write-offs, mark-to-market gains). E/P can swing for reasons that have nothing to do with value.
- **No costs, no dividends, no execution.** Excess returns use split-adjusted closes without dividends, which favours low-yield names slightly against SPY. They assume a fill at the rebalance close. Trading costs and market impact are not modelled.
- **Not a test of stock-signal or the DCF.** Line 2 tests only the mechanical factor-rank rule. Live calls in the ledger are settled separately (line 1).
- The rule was fixed before the run and was not tuned to these results. The two robustness checks and the 5-name variant are reported next to the base case, not instead of it.

## Revisions after review

An adversarial review (2026-11-29) re-derived the numbers and found no blocking bugs. These changes were made and every run was redone:

| Change | Effect on headline |
| --- | --- |
| NBIS added back to both universes as an RSI-only name (it had been excluded; the live module would rank it) | A, live rule: 21 → 25 dates, first call 2025-03-18 → 2024-11-18, spread -7.10% → -7.57%, t -1.42 → -1.78. B: 33 → 34 names |
| Point in time made strict: `filed` < D instead of <= D | Small: about 90 name-dates in B used a filing dated D |
| IBM Q4 2010 and Q4 2011 derived after snapping a 1-day fiscal-year start slip | IBM value was missing on 15 dates and growth on 27; now complete |
| Momentum baseline aligned with live `baselines.py` (every one of the last 21 sessions required; rounding before the ±5% band) | None on this data |
| Markdown output written with LF line endings | None |
| Removed a claimed gap in SNDK's price history (2025-02-20 to 2025-03-07); the CSV has every session | None |

Combined, B moved from 1810/3770, -0.33%, t -0.96 to 1820/3778, -0.27%, t -0.78; A with 5 names from 191/416, -2.05%, t -1.92 to 192/424, -2.21%, t -2.06.

## Sources

| Id | Document | Period | URL | Retrieved |
| --- | --- | --- | --- | --- |
| S1 | SEC EDGAR company ticker map (CIK lookup, read with a web-fetch tool) | current | https://www.sec.gov/files/company_tickers.json | 2026-11-29 |
| S2 | SEC XBRL companyfacts for the 34 names and 4 predecessor CIKs, 38 files (Reported) | filings 2009-2026 | https://data.sec.gov/api/xbrl/companyfacts/CIK##########.json | 2026-11-29 |
| S3 | Yahoo Finance chart endpoint, daily OHLCV and splits for 34 tickers and SPY (Market data) | 2010-01-04 to 2026-11-27 | https://query1.finance.yahoo.com/v8/finance/chart/{ticker} | 2026-11-29 |
| S4 | Backtest results (Backtest) | 2012-01-03 to 2026-11-17 | `comparison/backtest_data/results/` | 2026-11-29 |

## Notice

Research and scenario analysis from public data. Not investment advice, not a recommendation to buy or sell, and not a price target. Backtests and scenarios are not forecasts.
