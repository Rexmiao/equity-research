# Play 5: dcf — five-year DCF, sensitivity grids and reverse DCF

Read `common.md` first. This file adds what is specific to a discounted cash flow.

A DCF turns explicit assumptions into a value per share. Its job here is to make those assumptions visible and to show how much the answer moves when they change, not to produce one number. So every run shows three things together: the value under the stated assumptions, the WACC × terminal-growth grid, and the reverse-DCF growth rate that the current price implies (common.md §5).

## When to use

- "Build a DCF for X", "what is X worth on a DCF", "what growth is priced in", "DCF 模型", "反向 DCF".
- Use it for companies with positive, forecastable operating cash flow. For banks and insurers (debt is raw material, not financing), pre-revenue biotech or companies whose free cash flow is negative for the whole horizon, say the method fits badly and offer the valuation-compare play instead, or run it with that warning in the first line.
- For cyclicals (memory, autos, commodities, semicap), always run two cases: current margins and through-cycle ratios (see Steps 3 and Pitfalls).

## Inputs

Required (ask only for what is missing):
- Ticker. The price date defaults to the latest close.

Defaults you set and state as Assumptions (the user may override any of them):

| Input | Default | Why |
| --- | --- | --- |
| Base revenue | TTM from `sec.py` | Most recent full-year run-rate that is reported, not forecast |
| Growth path, 5 values | Guidance for year 1 where it exists; then a path you justify in one line | A DCF needs a view; make it explicit rather than hidden |
| EBIT margin path | TTM GAAP operating margin; plus a through-cycle case for cyclicals | GAAP keeps stock compensation as a cost |
| D&A %, capex % of revenue | TTM ratios from `sec.py` | Same period as the margin. If you use another margin period (e.g. the latest quarter as an exit rate), take D&A and capex from that same period, say it overrides the default, and still run the TTM case |
| ΔNWC % of incremental revenue | (NWC_t − NWC_t−1) ÷ (Rev_t − Rev_t−1) from the last two year-end balance sheets, NWC = receivables + inventory − payables & accrued | Growth ties up working capital |
| Tax rate | Company guidance, else the last full-year effective rate | Statutory rates overstate tax for many multinationals |
| Discount rate | CAPM: 10-year Treasury, 60-month beta (`dcf.py beta`), ERP 5.0%, cost of debt rf + spread for the rating, market-value weights | Every piece is sourced or a named assumption |
| Terminal growth | 2.5%, never ≥ WACC (the script refuses) | Near long-run nominal GDP; above it the firm eventually outgrows the economy |
| Exit EV/EBITDA | Optional cross-check only (deliberately: the grids and the reverse DCF are Gordon-based) | Multiples embed market mood; Gordon is the base method |
| Mid-year convention | On (also the script default; set `"mid_year": false` for end-year) | Cash arrives through the year, not on 31 December |
| Net debt | Cash + short- and long-term marketable investments − total debt incl. finance leases, at the latest quarter end | Debt-like items (customer deposits to be repaid, unfunded pensions) go in `other_claims` with a sign |
| Diluted shares | Latest quarter's diluted weighted count | Basic shares overstate value per share |

## Data

Follow common.md §1; label every input per §2. Where each input comes from:

- **Revenue, operating income, D&A, capex, balance sheet:** `scripts/sec.py --cik <CIK> --summary --cache-dir <output>/data --out <output>/data/<T>_sec_summary.json`. Cross-check base revenue, operating income and net cash against the latest release or 10-K/10-Q (common.md §1, item 1). Some companies tag total debt as `DebtAndCapitalLeaseObligations` or a custom name; if `debt_total` looks too small, read the balance sheet.
- **Long histories for the cycle helper:** `scripts/sec.py --cik <CIK> --concept <Concept> --quarters 80 --out <output>/data/<T>_q_<Concept>.json`, one file per concept. Revenue concept names change over time (`SalesRevenueNet` until about 2018, `RevenueFromContractWithCustomerExcludingAssessedTax` after); pass both.
- **Guidance, tax rate, customer deposits, rating:** the earnings release and prepared remarks (common.md §1, item 2). PDFs: download and extract the text.
- **Price and beta inputs:** `scripts/prices.py <T> SPY --range 5y --out-dir <output>/data`.
- **Risk-free rate:** U.S. Treasury daily par yield curve CSV (home.treasury.gov), 10-year column, on the price date.
- **ERP, spreads, exit multiples:** Assumptions unless you fetch a dated third-party source (label it Third-party).

Save every raw file under `<output>/data/`. If an input needs arithmetic (NWC %, market cap, ratios), do it in a small script saved next to the run, not by hand.

## Steps

1. Gather the data above. Write down the fiscal-year end and whether the TTM contains a 53-week year.
2. Beta (if using CAPM):
   `python scripts/dcf.py beta --stock <output>/data/<T>_daily.csv --bench <output>/data/SPY_daily.csv --months 60 --out <output>/data/<T>_beta_60m.json`
   It refuses month gaps and reports `beta_standard_error`; the last month may be partial. Quote the standard error and what ±1 se does to WACC (≈ se × ERP).
3. Cyclicals only — through-cycle ratios:
   `python scripts/dcf.py cycle --revenue <old_rev.json> <new_rev.json> --item ebit=<oi.json> --item d_and_a=<da.json> --item capex=<capex.json> --out <output>/data/<T>_cycle.json`
   Use the **equal-weighted mean** of yearly ratios: the revenue-weighted figure lets the boom year dominate. Use the longest window that covers at least two troughs, and report how many years each ratio used. Read the output's `warnings`: `missing_blocks` lists the years an item lacks, and items averaged over different years mix periods when combined; say so in the note. Sanity-check the min and max years against the filings.
   To add the case, either pass `--cycle <output>/data/<T>_cycle.json [--cycle-items ebit,d_and_a,capex]` to `dcf.py value` in Step 5 (it appends a through-cycle case and records the blocks used), or copy the means into a case under `cases` with a builder script.
4. Write `<output>/data/<T>_dcf_input.json` (schema in the `dcf.py` docstring). Put the base case first; add the second case under `cases`. Keep a `provenance` object recording each input's source id and label; the script ignores it.
5. Run:
   `python scripts/dcf.py value --input <output>/data/<T>_dcf_input.json --out <output>/data/<T>_dcf_result.json --out-md <output>/data/<T>_dcf_tables.md [--chart <output>/data/<T>_dcf.png]`
   Exit code 2 means invalid input; the message says which field.
6. Read the warnings. A terminal value above 75% of EV (Gordon or exit cross-check) means the result is mostly the terminal assumption; say so in the first paragraph.
7. Write the note from the template below, copying tables from `<T>_dcf_tables.md` verbatim. If you reword the script's sentences (exit cross-check, reverse DCF), keep the numbers identical and say they are reworded.
8. Ledger (only if the user wants calls tracked, common.md §7):
   `python scripts/dcf.py value --input ... --log <ledger.jsonl> --spy-ref-price <SPY close on price date> --spy-csv <output>/data/SPY_daily.csv --stock-csv <output>/data/<T>_daily.csv --ref-source "<source>" --model <model id>`
   `--spy-csv` and `--stock-csv` are both required with `--log`: the script refuses to log unless both closes on `price_date` match those files within 0.01. A judgment DCF logs as module `dcf-manual`; module `dcf` (`stock-playbook/dcf` in `comparison/PLAN.md`) is reserved for the rule-based `dcf.py auto`, so the two never share a method key.
   Rule (fixed): base-case value ÷ price − 1 ≥ +15% → bullish, ≤ −15% → bearish, otherwise neutral. Horizon defaults to 20 trading days only so the call is comparable with stock-signal; state that a DCF is a long-horizon valuation and its gap is not expected to close in 20 days.

## Rule-based variant: `dcf.py auto` (dcf-auto v1)

Use it when DCF readings must be comparable across names and rounds, as in the method comparison (`comparison/PLAN.md`). Every input is set by a fixed rule. Neither you nor the model chooses any of them, so the defaults table above does **not** apply. The rules are frozen as "dcf-auto v1". To change one, add a new version and keep settling the old calls.

Command:
`python scripts/dcf.py auto --facts <output>/data/companyfacts_<CIK>.json --ticker <T> --price-date <YYYY-MM-DD> --stock-csv <output>/data/<T>_daily.csv --spy-csv <output>/data/SPY_daily.csv --out-json <output>/data/<T>_auto.json --out-md <output>/data/<T>_auto.md [--write-input <output>/data/<T>_auto_input.json] [--full-history]`
- Use `--cik <CIK> [--cache-dir <output>/data]` to fetch the facts instead of passing `--facts`.
- The CSVs need five years of history (`prices.py --range 5y`) for the 60-month beta. A stock CSV that starts later is an input error. Pass `--full-history` only when the CSV starts at the ticker's listing (`prices.py --range max`); then fewer months are used (flagged), and fewer than 36 means no reading. The SPY CSV must always cover the 60 months.
- **Point in time.** Only companyfacts entries filed strictly before the price date are used. An entry filed on the price date may have come after that day's close. An earlier price date therefore uses the quarter that was public then.

| Input | Rule |
| --- | --- |
| Base revenue | TTM revenue (latest 4 consecutive quarters; sec.py's revenue concept) |
| Growth | g1 = TTM ÷ prior TTM − 1 from 8 consecutive quarters, clipped to [−20%, +50%]; g_t = g1 + (2.5% − g1) × (t − 1) ÷ 4, so year 5 = 2.5% |
| EBIT margin, D&A %, capex % | Equal-weighted mean of the quarterly ratios (item ÷ revenue) over the latest 12 consecutive revenue quarters that have the item. Needs at least 4 quarters, and the latest quarter must be one of them. Fewer than 12 quarters, or different quarter sets for different items, is flagged. Each ratio is held constant for 5 years; the revenue-weighted ratio is reported but not used. When sec.py's D&A concept is `Depreciation` alone, D&A = `Depreciation + AmortizationOfIntangibleAssets` (flagged), because GAAP EBIT is after that amortization. If the amortization is reported but not for the latest quarter, or intangibles exist without it, there is no reading. A TTM that spans more than 366 days (a 53-week year) is flagged |
| Tax, ΔNWC, terminal growth | 21%; 10% of incremental revenue; 2.5%; mid-year discounting |
| rf, ERP | 4.5% and 5.0%, fixed constants (not market quotes) |
| Beta | `beta` subcommand on adj_close month-ends up to the price date, 60 monthly returns versus SPY. Only with `--full-history` (a listing shorter than five years): the most available down to 36 (flagged). Clipped to [0.8, 2.5] |
| Cost of debt | TTM interest expense ÷ total debt, clipped to [rf, rf + 6%]; rf + 2% if it cannot be computed (flagged) |
| Weights | Equity = close × cover-page shares; debt = total debt at book value, as a proxy for market value |
| Cash | Cash and equivalents + short-term investments (sec.py's concepts, including `DebtSecuritiesCurrent`) + long-term marketable securities (only `MarketableSecuritiesNoncurrent` / `AvailableForSaleSecuritiesDebtSecuritiesNoncurrent` / `DebtSecuritiesNoncurrent`), all at the latest quarter end. An investment line not reported in the 730 days before that date counts as 0 (flagged). A line reported in that span but not at that date means no reading, because the company has probably moved it to another concept |
| Debt | sec.py `debt_total` at the latest quarter end |
| Shares | Cover-page `dei:EntityCommonStockSharesOutstanding` (not diluted) |
| Price | CSV close on the price date |

**Input errors.** These are operator mistakes, not the method failing. The script exits with code 2 and logs nothing when:
- a CSV is missing;
- either CSV has no close on the price date (a wrong date, a holiday or a stale download);
- the SPY CSV, or the stock CSV without `--full-history`, starts too late for 60 monthly returns;
- `--log` is given with a price date that is not an NYSE trading day, or without `--spy-ref-price`.

**No reading.** The script refuses, exits with code 3 and prints JSON with `"status": "no reading"` and the `reason`, when any of these holds:
- no quarterly revenue (for example a 20-F filer);
- fewer than 8 consecutive revenue quarters;
- operating income, D&A or capex is missing or lacks the latest quarter, or D&A is depreciation only while intangible amortization is reported without the latest quarter;
- the latest quarter end is after the price date or more than 180 days before it;
- cash, total debt or cover-page shares are missing or stale, or an investment line reported in the last 730 days is missing at the latest quarter end;
- the cover page shows two share counts on one date;
- beta has fewer than 36 monthly returns (`--full-history` only);
- the value path rejects the derived inputs.

With `--log`, a refusal is written as reading "none" ("No reading", not settleable) with the reason. Do not fill the gap by hand.

**Reading and logging.** The reading uses the same ±15% rule. `--log <ledger>` needs `--spy-ref-price` (the round's SPY close). It checks that price and the stock close against the CSVs within 0.01, as `value` does, and logs both rounded to 4 decimals. Lines go to module `dcf`, the `stock-playbook/dcf` method of `comparison/PLAN.md`. The ledger detail carries the rule version, every derived input, the beta and cost-of-debt derivation, the ratio windows and the flags.

**Limits to state.**
- Through-cycle averaging over 12 quarters can still sit at a cyclical peak or trough.
- Clipped growth on a boom year still compounds.
- Book debt stands in for market debt.
- The fixed rf may differ from the current Treasury yield.
- These readings measure a mechanical rule, not a considered valuation.

## Formulas (what the script does)

- R_t = R_t−1 × (1 + g_t); EBIT_t = R_t × margin_t (or EBITDA margin × R_t − D&A_t).
- FCF_t = EBIT_t − tax × max(EBIT_t, 0) + D&A_t − capex_t − nwc% × (R_t − R_t−1). No tax credit on losses.
- Discount factor (1 + WACC)^−t, or ^−(t − 0.5) with mid-year.
- Terminal year N+1 is recomputed at growth g with year-N ratios; TV = FCF_N+1 ÷ (WACC − g), discounted at N (N − 0.5 mid-year). Exit TV = multiple × EBITDA_N, discounted at N.
- Implied exit EV/EBITDA = Gordon TV moved to year-end N, TV × (1 + WACC)^(N − exponent), ÷ EBITDA_N. Implied perpetual growth of the exit TV = the g at which the Gordon PV(TV), with FCF_N+1 recomputed at g, equals PV(exit TV): g = (K·W − R·a) ÷ (R·(a − nwc%) + K), R = R_N, a = after-tax EBIT + D&A − capex per unit of revenue, K = exit TV × (1 + W)^−(N − exponent).
- Equity = EV + cash − debt + Σ other_claims; value per share = equity ÷ diluted shares.
- Reverse DCF: bisection for one constant growth rate across all five years that makes value per share = price, everything else fixed.

## Pitfalls specific to this play

- **Cyclical peak margins.** Capitalising a record margin for five years plus a perpetuity is the classic DCF error on cyclicals. Always show the through-cycle case next to it, and never present the current-margin case alone.
- **Through-cycle ratios on a peak revenue base** still flatter the result if revenue itself is cyclical. Say so; the growth path must carry the downturn.
- **Steady-state capex vs D&A.** If terminal capex ≫ D&A while g is only 2–3%, the perpetuity assumes heavy investment with little growth; if capex < D&A, it assumes the asset base shrinks forever. Comment on the year-5 ratio.
- **Beta.** A high-volatility stock's 60-month beta can push WACC far above market norms. That is a sourced input, not an error; show the grid and the reverse DCF rather than swapping in a friendlier beta. If you use another beta, label it and give its source.
- **Net cash and debt-like items.** Use the latest quarter end, add long-term marketable investments, include finance leases in debt, and decide explicitly about customer deposits, pensions and minority interests.
- **Mixed periods.** A quarterly exit-rate margin with TTM D&A and capex (or through-cycle ratios averaged over different years) builds an EBITDA margin that no period had. Take every ratio from the same period, or say which ones differ.
- **ΔNWC % from one boom year** is unstable, and the script applies it symmetrically, so a modelled downturn releases working capital. Prefer a multi-year average, or show the result with trade receivables only; check whether total receivables include non-trade items.
- **53-week years and calendar mismatches** inflate the TTM base by about 2%.
- **GAAP vs non-GAAP.** Use GAAP operating income unless the user asks; non-GAAP excludes real stock-compensation costs.
- **Do not tune inputs to hit the price.** That is what the reverse DCF is for.
- **Wording.** "Value under these assumptions", never "fair value", "intrinsic value", "target" or "upside to". Value ÷ price − 1 is a gap under assumptions, not a return forecast.

## Output template

File: `<output>/<YYYY-MM-DD>_<TICKER>_dcf.md` (Chinese) and/or `.en.md` (English). Plain Markdown tables.

### English

```markdown
# {TICKER} — five-year DCF, value under these assumptions ({PRICE_DATE} close {PRICE})

**What was asked:** {one line}.

## Result
| Case | Value per share under these assumptions | Value / price − 1 | TV share of EV | Reverse-DCF constant growth |
| --- | --- | --- | --- | --- |
| {base case} | ... | ... | ... | ... |
| {second case} | ... | ... | ... | ... |

{Two or three sentences: which assumption drives the gap between cases; what the reverse DCF says the price requires.}
{Warnings from the script, if any.}

## Base case: FCF table, bridge, sensitivity
(copy from {T}_dcf_tables.md: CAPM table, FCF table, bridge, WACC × g grid, margin × growth grid, reverse DCF line, exit cross-check)

## Second case
(same tables)

## Assumptions
| Input | Value | Label | Chosen by | Source |
| --- | --- | --- | --- | --- |

## What this does not tell you
- {specific limits of this run: margin path, cycle, beta, data gaps}

## Ledger
{"Not logged." or the reading, the rule, the 20-day horizon and the long-horizon caveat.}

## Sources
| Id | Source | Period / date | Link | Type |
| --- | --- | --- | --- | --- |

## Notice
Research and scenario analysis from public data. Not investment advice, not a recommendation to buy or sell, and not a price target. Backtests and scenarios are not forecasts.
```

### 中文

```markdown
# {TICKER}｜五年 DCF：在这些假设下的价值（{PRICE_DATE} 收盘价 {PRICE}）

**问题：** {一句话}。

## 结果
| 情形 | 在这些假设下的每股价值 | 价值 / 股价 − 1 | 终值占 EV 比例 | 反向 DCF 隐含的固定增速 |
| --- | --- | --- | --- | --- |
| {基准情形} | ... | ... | ... | ... |
| {第二情形} | ... | ... | ... | ... |

{两三句话：哪一项假设造成两种情形的差距；反向 DCF 说明当前股价需要什么样的增长。}
{脚本给出的警告（如有）。}

## 基准情形：自由现金流表、价值桥、敏感性
（从 {T}_dcf_tables.md 原样复制；表头可译成中文，数字不改）

## 第二情形
（同上）

## 假设
| 输入 | 数值 | 类型 | 由谁设定 | 来源 |
| --- | --- | --- | --- | --- |

## 这项分析不能告诉你什么
- {本次运行特有的局限}

## 观点记录
{“未记录。”或：读数、规则、20 个交易日期限，以及“DCF 是长期估值方法”的说明。}

## 来源
| 编号 | 来源 | 期间／日期 | 链接 | 类型 |
| --- | --- | --- | --- | --- |

## 说明
基于公开资料的研究与情景分析，不是投资建议，不是买卖推荐，也不是目标价。回测与情景都不是预测。
```

Use the same source ids ([S1]) in both languages. In Chinese write “在这些假设下的价值”, never “合理价值”“内在价值”或“目标价”.
