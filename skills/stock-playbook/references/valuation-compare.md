# Play 4: valuation-compare

Put two stocks side by side on five valuation multiples at the same close, say which looks cheaper on each, and say why that comparison may be unfair. Read `common.md` first; this file only adds what is specific to this play.

## When to use

- "Compare the valuation of X and Y", "is MU cheaper than AMD", "X vs Y on P/E and EV/EBITDA", "估值对比", "哪个更便宜".
- Two US-listed operating companies that file with the SEC. For more than two names, use `factor-rank`. For banks, insurers and REITs, EV/EBITDA and P/FCF mean little, so say so and use P/B and P/E only.
- Do not use it to answer "which should I buy". A lower multiple is a description, not a verdict (common.md §5).

## Inputs

Required: two tickers.

Defaults (state them in the output):
- **Price date:** the latest completed US close, the same for both tickers.
- **Metrics:** trailing P/E (GAAP diluted, TTM), EV/EBITDA (TTM), EV/Sales (TTM), P/FCF (TTM), plus a fifth metric.
- **Fifth metric:** forward P/E, or PEG if the user asks for it, **only if both tickers have a sourced, dated estimate**. Otherwise use P/B. Why: an estimate pulled from memory is the most common invented number in valuation work, and an estimate for only one side is not a comparison.
- **History:** 12 quarters of each stock's own range (on by default; needs the prices CSV to cover them).
- **Language:** the user's.

## Data

All from common.md §1. Label each figure as in common.md §2.

| Input | Where from | Label |
| --- | --- | --- |
| Close on the price date | `prices.py` CSV (Yahoo chart); cross-check one quote tool (for example moomoo `history-kline`) | Market data |
| Shares outstanding | 10-Q/10-K cover page (`dei:EntityCommonStockSharesOutstanding`, via `sec.py`) | Reported |
| Cash, short-term investments, debt, book equity | Latest balance sheet (`sec.py`, then the filing itself) | Reported |
| TTM revenue, operating income, net income, D&A, operating cash flow, capex | `sec.py` quarterly/TTM derivation | Reported / derived |
| TTM diluted EPS | FY EPS when the latest filing is a 10-K; otherwise FY − prior YTD + current YTD | Reported / derived |
| Goodwill + intangibles (optional) | Balance sheet (`Goodwill` + `IntangibleAssetsNetExcludingGoodwill`, via `build`) | Reported |
| Split events | `valuation_compare.py splits` (Yahoo chart endpoint, `events=split`), saved as `<TICKER>_splits.json` | Market data |
| Forward EPS or growth | Company guidance or a named consensus source with date and `period_end`; never memory | Guidance / Third-party |
| History | `sec.py` quarters + the prices CSV at each quarter end | Reported + Market data |

Cross-check against the filing itself (the R-pages under `https://www.sec.gov/Archives/edgar/data/<CIK>/<accession without dashes>/` are easy to read) at least: debt, D&A, TTM EPS and cash. Companyfacts often gets these wrong in a quiet way:
- **Debt:** the `LongTermDebt` tag can be notes only. Use current debt + long-term debt as shown on the balance sheet. Say whether finance leases are included.
- **D&A:** some companies split it over several tags or use custom ones. Pass the tags with `--da-concepts` and check them against the cash-flow statement. A tag can also change meaning over time (for example, quarterly values that once included acquisition amortization); `build` drops a history quarter whose derived value is negative or more than 2× the latest level, but a smaller shift passes, so look at the quarterly series.
- **EPS:** Q4 EPS is never filed on its own, and per-share figures do not add up exactly.

## Steps

1. **Fix the price date.** Use the latest close that both tickers have. Fetch prices:
   `python scripts/prices.py MU AMD --range 5y --out-dir <output>/data`
2. **Pull SEC data** (it caches companyfacts in `data/`):
   `python scripts/sec.py --cik 723125 --summary --cache-dir <output>/data --out <output>/data/MU_sec_summary.json`
   Read `missing` and `stale`; each one is a line to take from the filing.
3. **Save split events** (needed because the prices CSV is split-adjusted and filed share counts are not):
   `python scripts/valuation_compare.py splits MU AMD --range 5y --out-dir <output>/data`
   The range must reach back past the first history quarter. An empty `splits` list in the file means "checked, none".
4. **Build each input JSON:**
   `python scripts/valuation_compare.py build --ticker MU --cik 723125 --cache-dir <output>/data --prices <output>/data/MU_daily.csv --price-date 2026-11-27 --history-quarters 12 --splits <output>/data/MU_splits.json --out <output>/data/MU_input.built.json`
   Add `--da-concepts A,B` or `--debt-concepts A,B` when the defaults are wrong for that company. Read `todo`: every entry is a gap to fill from the filing, or to leave empty. Never guess one.
5. **Check and patch** a copy (`MU_input.json`), preferably with a small script kept next to the data so the edits can be seen and rerun. Add source ids, long-term investments (sensitivity only), forward estimates with `source`, `label` and `period_end`, and one-line `notes` on items that distort TTM, such as one-offs, discontinued operations, 53-week years or customer deposits. Keep the `.built.json` copy. The splits list comes from step 3, not from memory.
6. **Run the comparison:**
   `python scripts/valuation_compare.py compare <output>/data/MU_input.json <output>/data/AMD_input.json --out-md <output>/data/result.md --out-json <output>/data/result.json [--chart <output>/data/chart.png]`
   - Exit code 2 with "price dates differ" means you mixed closes. Fix the inputs. Pass `--allow-date-mismatch` only when the user accepts it, and report the flag.
   - `--fifth forward_pe|peg|pb` forces the fifth metric. With `auto`, the script picks it.
7. **Write the note** with the template below. Copy the tables from `result.md` verbatim. Restate each flag in plain words, keeping its code, severity and numbers. Turn each fairness note into plain sentences in "Why the comparison may be unfair" or "What this does not tell you", and check that every sentence matches the direction of the result (who is cheaper, who has the higher margin).
8. **Check** (common.md §6). Four figures carry the conclusion: price, TTM EPS, EBITDA and debt for each side. Trace them to the sources. No ledger logging: this play gives no directional reading.

## Rules the script applies

- Market cap = price × cover-page shares. EV = market cap + debt − cash − short-term investments. Long-term investments go only into a sensitivity line, because they are not always liquid.
- P/E = price / TTM diluted EPS; EV/EBITDA uses EBITDA = operating income + D&A, labelled Calculation, not the company's adjusted EBITDA; P/FCF uses FCF = operating cash flow − capex.
- Any denominator ≤ 0 makes the metric **n/m** (not meaningful), and that row says "not comparable". A loss-maker never gets a negative P/E ranked as cheap.
- On each metric, the lower multiple looks cheaper. Gap = higher / lower − 1. A gap under 0.5% is reported as "about equal".
- NaN, Infinity and non-numeric values are rejected; so are repeated history dates.
- History percentile: share of the stock's own valid quarter-end values at or below today's value, on the history basis (P/E = market cap / TTM net income), so today is measured the same way as the past. Fewer than 8 valid quarters is marked fragile. Percentiles rest on at most 12 overlapping quarterly observations and are descriptive only; quarters with n/m values are excluded, which lowers the percentile of today's value; fundamentals are matched to the quarter-end price, before they were published.
- History shares are restated onto the split-adjusted price basis: each row's filed share count is multiplied by every split after its `shares_as_of` date up to the price date. A share count that still jumps by more than 1.4× between rows is flagged HISTORY_SHARE_JUMP (a split is probably missing).
- Debt in history uses the same tag combination as the latest quarter; a row where a component present then is missing is left null.
- Cross-ticker checks cover EBITDA too: EBITDA given directly on one side and derived on the other is flagged EBITDA_DEFINITION_MIX. GAAP/non-GAAP is read from the `basis` text ("Non GAAP", "Adjusted (non-GAAP)" and similar count as non-GAAP). Forward estimates need `period_end`; windows more than 45 days apart are flagged, and a growth value between 0 and 1 is flagged as a likely fraction.
- Every price, share, cash, debt, equity and TTM figure should carry `source`; missing ones are flagged SOURCE_MISSING.
- Fairness rules: growth gap ≥ 20 pp, operating-margin gap ≥ 15 pp, own operating-margin range ≥ 25 pp (cyclical), capex/revenue gap ≥ 10 pp, net cash ≥ 10% of market cap, goodwill + intangibles ≥ 30% of equity on one side with a gap ≥ 20 pp, plus your `notes`. The growth and margin sentences say whether the result runs with or against the gap.

## Pitfalls specific to this play

- **Cyclicals at peak earnings.** Memory, steel and shipping look cheapest on trailing P/E exactly when margins peak. Always show the own-history margin range next to the multiples.
- **Different fiscal calendars.** Micron's year ends near 31 August (some years have 53 weeks), AMD's in late December. A TTM that ends a quarter earlier can miss a turn in the cycle. Print both period ends.
- **GAAP vs adjusted.** Company "adjusted EPS" or "adjusted EBITDA" belongs in a separate, labelled column, never mixed with GAAP. Acquisition amortization (AMD) depresses GAAP EPS but not EBITDA. Say which metric that distorts.
- **Non-cash or one-off items in TTM.** Warrant charges, impairments, tax benefits and divestitures. Do not adjust the numbers; name the item and its size in `notes`.
- **Cash that is not free.** Customer deposits or prepayments raise cash and lower EV. Say so, and point to the liability.
- **Share count.** Cover-page shares are basic shares at a date after the quarter end. EPS is diluted. That is normal, but after a split, EPS and price must be on the same basis. The script's EPS × shares ÷ net income check catches a 10× mismatch today; in history, only the `splits` list protects you, so always run step 3.
- **P/B after acquisitions.** Goodwill and acquisition intangibles inflate book equity, so P/B compares acquisition accounting with organically built book. Show goodwill + intangibles / equity and the tangible P/B sensitivity line; tangible book can be small or negative.
- **Warrant, investment and tax items below operating income.** They move net income and P/E but not EBITDA or FCF. Say which metric each item touches, and do not claim a direction for a non-GAAP P/E you did not compute.
- **Third-party P/E** (quote apps, websites) often uses last fiscal-year EPS, not TTM. If it disagrees with the script's figure, explain the basis. Do not switch to it.

## Output template (English)

```markdown
# <A> vs <B>: valuation comparison at the <YYYY-MM-DD> close

**What was asked:** <one line>

## Result
<metric table from result.md: metric | A | B | looks cheaper | gap | formula>
<one or two sentences: on how many of the five metrics each looks cheaper, and the biggest caveat>

## Inputs
<inputs table from result.md, with source ids per row>

## Own history
<history table from result.md; one sentence on where each stock sits in its own range>

## Why the comparison may be unfair
- Growth: ...
- Margins and cyclicality: ...
- Capital intensity / balance sheet / one-off items: ...

## Flags
<each flag from result.md in plain words, keeping its code, severity and numbers>

## Assumptions
| Assumption | Value | Chosen by |
| --- | --- | --- |
| Price date | <date> | user / default |
| Fifth metric | <P/B or forward P/E> and why | default rule |
| Debt definition | <current + long-term, incl./excl. leases> | you |
| Cash definition | cash + short-term investments | default |
| Capex | gross PP&E payments (incentives / disposals not netted, unless stated) | default |
| History window | <n> quarters | default |

## What this does not tell you
<run-specific limits: trailing vs forward, cycle position, items not adjusted, data gaps>

## Sources
| Id | Document | Period | URL | Retrieved |
| --- | --- | --- | --- | --- |

## Notice
Research and scenario analysis from public data. Not investment advice, not a recommendation to buy or sell, and not a price target. Backtests and scenarios are not forecasts.
```

## Output template (Chinese)

```markdown
# <A> 对比 <B>：<YYYY-MM-DD> 收盘价下的估值对比

**问题：** <一句话>

## 结果
<来自 result.md 的指标表：指标 | A | B | 看起来更便宜 | 差距 | 公式>
<一两句：五个指标中各自在几个上更便宜，以及最大的保留意见>

## 输入
<来自 result.md 的输入表，每行注明来源编号>

## 自身历史区间
<来自 result.md 的历史表；一句话说明各自处于自身区间的什么位置>

## 为什么这个对比可能不公平
- 增长：……
- 利润率与周期性：……
- 资本开支强度／资产负债表／一次性项目：……

## 提示标记
<result.md 中的每个标记，用通俗语言写出，保留代码、级别和数字>

## 假设
| 假设 | 取值 | 由谁设定 |
| --- | --- | --- |
| 价格日期 | <日期> | 用户／默认 |
| 第五个指标 | <P/B 或远期 P/E> 及原因 | 默认规则 |
| 债务口径 | <流动＋长期，含／不含租赁> | 你 |
| 现金口径 | 现金＋短期投资 | 默认 |
| 资本开支 | 购建固定资产的总支付（未扣除补贴／处置收入，除非另行说明） | 默认 |
| 历史窗口 | <n> 个季度 | 默认 |

## 这份分析不能告诉你什么
<针对本次运行的局限：历史倍数与远期、周期位置、未调整项目、数据缺口>

## 来源
| 编号 | 文件 | 期间 | 网址 | 获取日期 |
| --- | --- | --- | --- | --- |

## 声明
基于公开资料的研究与情景分析，不是投资建议，不是买卖推荐，也不是目标价。回测与情景都不是预测。
```
