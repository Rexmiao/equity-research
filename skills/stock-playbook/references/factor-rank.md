# factor-rank: multi-factor ranking on E/P, growth and RSI

Rank a list of stocks by a weighted blend of three standardised factors: value (earnings yield), growth, and RSI(14). The script does all the arithmetic and also shows how much the order depends on the weights. Read `common.md` first.

## When to use

- "Rank these stocks", "which of these is cheapest and fastest-growing", "score my watchlist on P/E, growth and RSI", "多因子排名", "给这几只股票打分排序".
- The user has a list of names (at least 3; 5 or more recommended) they want compared on the same footing at one price date.
- Not for one name (use `stock-signal`), and not for a deep valuation (use `valuation-compare` or `dcf`). A ranking says only where each name sits *relative to the others in this list*. It says nothing about whether any of them is cheap in absolute terms.

## Inputs

Required:
- **Tickers**: at least 3 (5 or more recommended; at least 6 if the user wants the terciles logged). With fewer than about 10, say that the z-scores are fragile.
- **Price date**: one date for every name (common.md §2). The default is the latest close. The script refuses rows with different `price_date` values; `--allow-mixed-dates` overrides that with a warning, and such a run cannot be logged.

Defaults (state each one in the output; the user may change any):

| Setting | Default | Why |
| --- | --- | --- |
| Weights | value 1, growth 1, rsi 1 | No factor has earned more weight without a test. |
| Value measure | E/P = TTM diluted EPS / price | P/E breaks with losses: a negative P/E looks "cheap". E/P keeps loss-makers at the bottom. |
| Growth measure | TTM revenue y/y | Revenue is rarely negative, and it is less distorted by one-off items than EPS. `--growth-metric eps` is the alternative; it is undefined when either year's EPS is ≤ 0. Give the prior year as `net_income_ttm_prior` (list) plus `diluted_shares_prior`, or as `eps_ttm_prior`, so the script builds both EPS figures the same way. |
| RSI mode | `reversion`: low RSI scores well | RSI(14) covers about three weeks. Returns over the past month tend to partly reverse (the short-term reversal effect), while price momentum is documented at 3-12 months, not 14 days. Use `momentum` if the user says so, and then say that it treats RSI as trend-following. |
| Winsorising | `mad`: clip to median ± 3 × 1.4826 × MAD | With 5-15 names, 5/95 percentile clipping trims a real value from both ends of every factor. A ±3σ clip can never bind when n < 11, because an outlier inflates σ itself. MAD clipping catches one extreme name without touching the rest. `pct` (5/95) and `none` are available. |
| Sector-neutral | off | Turn it on when the list mixes sectors with different normal multiples. It only applies to sectors with ≥ 3 names; others keep the cross-sectional z, and the script flags them. The composites then mix two kinds of z and are not all on one scale; the script prints a warning saying how many names got the within-sector z, and the note must repeat it. |
| Ledger horizon | 20, versus SPY | Matches stock-signal. `ledger.py` counts the horizon in weekdays and does not skip exchange holidays, so a holiday inside the window makes it 19 trading days or fewer. Log only if the user wants calls tracked. |

## Data

Follow common.md §1. For each name:

| Input | Source | Notes |
| --- | --- | --- |
| Daily closes (price on the date, RSI) | `scripts/prices.py T1 T2 ... SPY --range 2y --out-dir <output>/data` [Market data] | Two years gives the Wilder smoothing more than enough history. Cross-check the last close against a read-only quote tool. If a ticker's latest rows are empty (it happens right after a split), fill those dates from another source, keep the original file, and say so. |
| TTM net income, diluted shares, TTM revenue and the prior TTM | `scripts/sec.py --cik <CIK> --summary --cache-dir <output>/data/sec_cache --out <output>/data/<T>_sec_summary.json` [Reported] | Use the last 4 quarters and the 4 before them from `flows.*.quarters`. EPS = TTM net income / latest-quarter weighted diluted shares, so every name uses the same definition (sec.py gives no TTM EPS because Q4 EPS is not filed separately). |
| Results newer than the last 10-Q/10-K | The earnings 8-K (Ex. 99.1), read as text | Check each company's filing list. If an 8-K with item 2.02 is newer than the last 10-Q, the XBRL data is a quarter stale; build TTM from the press release (FY − 9M + 9M) and label it. |
| Foreign private issuers (20-F / 6-K) | 20-F XBRL for full years; quarterly 6-K exhibits read as text | companyfacts carries no quarterly data for them. Build TTM as FY + 9M(current) − 9M(prior), and make sure the prior-year figures share the same continuing-operations basis. |
| Splits after the last filing | Yahoo `events.splits` or the company's announcement | Pass `split_factor` so that EPS matches the split-adjusted price. It converts every per-share figure in the row (shares ×, `eps_ttm` and `eps_ttm_prior` ÷), so enter them all as filed. |
| Sector (optional) | User or company filings | Free text. Names must match exactly to share a sector. |

Save everything under `<output>/data/`, including a JSON of any hand-transcribed filing figures with their URLs.

## Steps

1. Get the closes for every ticker and SPY, and confirm that every CSV has a row on the price date.
2. Run `sec.py` for each CIK. For each name, check the latest quarter end against the filing list (step 3 of Data), check for 14-week quarters (a 53-week TTM inflates growth a little), and check for splits.
3. Write `<output>/data/factor_rank_input.json` in the script's schema (`python scripts/factor_rank.py -h`). Enter TTM figures as lists of the quarters (or signed FY / 9M parts) so that the script does the sums. Every value must be a JSON number; the script rejects strings, NaN and Infinity. Put the derivation in `notes`, including any share count that is not the latest-quarter diluted figure (for example a loss quarter, where diluted equals basic).
4. Run the base case. Write the JSON with `--out-json`, not a shell `>` redirect: on Windows PowerShell `>` re-encodes the output (UTF-8 with BOM, or UTF-16), and the file then fails a plain UTF-8 JSON read.
   ```
   python scripts/factor_rank.py --input <output>/data/factor_rank_input.json --out-json <output>/data/result_default.json --out-md <output>/data/result_default.md --chart <output>/<date>_<NAME>_factor-rank.png
   ```
5. Run the robustness checks and keep their JSON:
   ```
   python scripts/factor_rank.py --input ... --rsi-mode momentum --out-json <output>/data/result_momentum.json --out-md <output>/data/result_momentum.md
   python scripts/factor_rank.py --input ... --winsor pct --out-json <output>/data/result_winsor_pct.json --out-md <output>/data/result_winsor_pct.md
   python scripts/factor_rank.py --input ... --sector-neutral --out-json <output>/data/result_sector_neutral.json --out-md <output>/data/result_sector_neutral.md   # if sectors are mixed
   ```
6. Write the note with the template below, copying the script's numbers exactly. Read the composite as a relative position: say which factor drives each top and bottom name (the contribution table), which names move under the weight-doubling and RSI-mode checks, and which flags matter.
7. Only if the user asked to track calls, and only after the closes for every name and SPY have been checked against a second source:
   ```
   python scripts/factor_rank.py --input ... --log --closes-verified --ledger <output>/ledger.jsonl --spy-csv <output>/data/SPY_daily.csv --model <model-id>
   ```
   The rule is fixed: with k = n // 3, the top k names are bullish, the bottom k bearish, and the rest neutral, all versus SPY. Logging needs at least 6 names and one common price date. The script checks every name before writing the first line, and if `ledger.py` fails part-way it truncates the ledger back to its size before the run, so a failed run leaves no partial tercile set; check the error, fix it and rerun.

## Pitfalls

- **GAAP net income carries non-operating gains.** Mark-to-market gains on equity stakes can make TTM net income exceed operating income (as with large investment gains at big tech companies or at AI-cloud names). E/P then looks cheaper than the business is. Compare TTM net income with TTM operating income and flag any name where they diverge sharply. Do not swap in non-GAAP EPS for just one name.
- **Stale quarters.** Some companies report by 8-K a week or more before filing the 10-Q. Ranking one name on data a quarter older than the rest biases its growth and E/P.
- **Fiscal calendars.** TTMs end on different dates (for example July versus September). Print each name's `period_end`. A 14-week quarter inside one TTM adds about 2% to that year.
- **Splits.** Filing EPS and share counts are pre-split until the next filing; the price CSV is already adjusted.
- **Extreme growth from a tiny base.** A company growing 500% from a small base dominates the growth z. That is why the default winsorising exists; report the clipped value.
- **RSI clusters.** When the whole list has sold off together, RSI values bunch within a few points, and z-scores blow tiny differences up to ±1.5. Show the raw RSI range next to the z. A name with no price change at all over the window (a halt) has an undefined RSI; the script treats the factor as missing and flags it.
- **Loss-quarter share counts.** In a loss quarter the reported diluted count equals basic. If the TTM is a profit, the EPS is then slightly overstated; say so in the data notes.
- **Horizon mismatch.** RSI is a days-to-weeks signal; E/P and growth play out over quarters to years. The composite blends them, so it is a screen, not a timing tool. The script always prints this warning; keep it in the note.
- **Relative, not absolute.** The top name in a list of expensive stocks is still expensive. Terciles are relative to the list, not to the market.
- **Small n.** With 7 names, moving one name in or out of the list can reorder the rest. Say so.

## Output template

File: `<output>/<YYYY-MM-DD>_<NAME>_factor-rank.md` (Chinese) and/or `.en.md`. `<NAME>` is a short label for the list.

### English

```markdown
# Factor ranking: <list label> at the <price date> close

**What was asked:** <one line>

## Result
<base-case table from the script: rank, ticker, bucket, price, EPS TTM, P/E, E/P, growth, RSI(14), z per factor, composite>

<contribution table>

What drives the order: <2-4 sentences: which factor puts each top and bottom name there; quote the contributions>

## How robust the order is
<weight-sensitivity table (each factor's weight doubled)>
| Check | Rank order | Changes vs base |
| --- | --- | --- |
| RSI mode = momentum | ... | ... |
| Winsor 5/95 | ... | ... |
| Sector-neutral | ... | ... |

## Data notes and flags
<per-name derivation: TTM window, period end, stale-data fixes, splits, script flags>

## Assumptions
| Assumption | Value | Set by |
| --- | --- | --- |
| Weights | ... | user / default |
| RSI mode | ... | ... |
| Growth metric | ... | ... |
| Winsorising | ... | ... |
| EPS definition | TTM GAAP net income / latest-quarter weighted diluted shares | default |
| Price date | ... | ... |

## What this does not tell you
<specific to this run: horizon mismatch, GAAP distortions found, small n, RSI clustering, relative-only reading>

## Sources
| Id | Document | Period | URL | Retrieved |
| --- | --- | --- | --- | --- |

## Notice
Research and scenario analysis from public data. Not investment advice, not a recommendation to buy or sell, and not a price target. Backtests and scenarios are not forecasts.
```

### 中文

```markdown
# 多因子排名：<名单名称>，<价格日期> 收盘

**问题：** <一句话>

## 结果
<脚本输出的基准表：排名、代码、分组、价格、TTM EPS、市盈率、盈利收益率、增长、RSI(14)、各因子 z 值、综合分>

<贡献分解表>

排序的驱动因素：<2-4 句，说明首尾各名由哪个因子决定，引用贡献值>

## 排序稳健性
<权重敏感性表（各因子权重翻倍）>
| 检验 | 排序 | 相对基准的变化 |
| --- | --- | --- |
| RSI 模式 = 动量 | ... | ... |
| 5/95 缩尾 | ... | ... |
| 行业中性 | ... | ... |

## 数据说明与标记
<逐只说明：TTM 区间、期末日、过期数据的处理、拆股、脚本标记>

## 假设
| 假设 | 取值 | 设定者 |
| --- | --- | --- |
| 权重 | ... | 用户 / 默认 |
| RSI 模式 | ... | ... |
| 增长口径 | ... | ... |
| 缩尾方法 | ... | ... |
| EPS 口径 | TTM GAAP 净利润 / 最近一季加权稀释股数 | 默认 |
| 价格日期 | ... | ... |

## 这份分析不能告诉你什么
<针对本次：期限错配、发现的 GAAP 失真、样本小、RSI 聚集、只是相对排序>

## 来源
| 编号 | 文件 | 期间 | 链接 | 获取日期 |
| --- | --- | --- | --- | --- |

## 声明
基于公开资料的研究与情景分析，不是投资建议，不是买卖推荐，也不是目标价。回测与情景都不是预测。
```
