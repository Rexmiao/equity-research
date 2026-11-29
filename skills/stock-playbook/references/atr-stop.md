# atr-stop: ATR trailing stop

Design a chandelier-style ATR trailing stop for a long position, print where the rule's stop sits today, and test the rule on history against holding with no stop and a fixed-percent stop. Read `common.md` first; this file adds only what is specific to this play.

## When to use

- "Where would an ATR trailing stop be for my AMD position bought on June 1?"
- "Does a 3×ATR stop beat a plain 8% stop on SPY?" / "Which k works for a volatile stock?"
- "追踪止损放在哪", "ATR 止损回测", "吊灯止损".

Not for: picking entries (the entries here are a fixed, simple rule or the user's own list), intraday stops (daily bars only), or short positions (long side only). If the user wants an entry rule with stop and take-profit, that is `mean-revert`.

## Inputs

Required:
- Ticker (one per run; run SPY as well when the user wants a benchmark comparison).
- Mode: `level` (today's rule stop for a position) or `test` (history).
- For `level`: the entry date and, if known, the entry price. With no date, the entry is the latest close, which shows only the initial stop distance.
- Entry prices the user gives (`--entry-price`, or `entry_price` in `--entries-csv`) are quoted prices. When dividend adjustment is on, the script multiplies each one by that bar's adj_close/close so it matches the bars, and it warns (and keeps the price) when it falls outside the bar's low-high range. Check the warnings before using the result.

Defaults (say which you used):

| Input | Default | Why |
| --- | --- | --- |
| ATR method | Wilder (RMA, alpha = 1/n) | The original ATR definition; `--atr-method simple` uses a plain n-day mean of true range |
| ATR period n | level 22; test 14 and 22 | 22 ≈ one trading month (classic chandelier); 14 is Wilder's default |
| Multiple k | level 3; test 1.5, 2, 3, 4 | 3 is the classic chandelier; the grid shows the trade-off between tight and loose |
| Anchor | highest high since entry | `--anchor close` uses the highest close, which ignores intraday spikes |
| Test entries | `trend:50` (close crosses above its 50-day SMA; the script's default); also `every:20` as a robustness check | A simple, mechanical entry so the test is about the stop, not the entry. Or the user's own trades via `--entries-csv` |
| Fill | signal at the close, fill at the next open | No look-ahead |
| Horizon H | 60 trading days for every strategy | All three strategies compared over the same window |
| Fixed stops | 8% and 15% below entry | A common tight and a common wide fixed stop |
| Whipsaw window | 20 trading days | About a month |
| Cost | 10 bps round trip | Liquid US large caps; raise it for small caps |
| Dividends | adjusted in test mode, unadjusted in level mode (the script's defaults; `--adjust` / `--no-adjust` override) | Total-return prices for a fair "hold" baseline; levels stay in quoted prices |
| Cash while flat | 0% | Stopped trades sit in cash for the rest of the window; the script reports mean return per day held next to the per-trade mean |
| History | 10 years | Covers several volatility regimes |
| Split date | midpoint of the history; pass `--split-date` explicitly (the script has no default) | A crude in-sample / out-of-sample check on the grid |

## Data

- Daily OHLC from `scripts/prices.py TICKER SPY --start <10y ago> --end <last close> --out-dir <output>/data` (common.md §1.3). Save the JSON summary it prints; its URL and retrieval date go in the source table. Open, high and low are required: a close-only CSV cannot test a stop.
- Cross-check the last two or three closes with a read-only quote tool if one is available (common.md §1.3), and record both sources.
- A user's trade list (`entry_date,entry_price[,timing]`) stays local (common.md §8).
- No fundamentals are needed. Nothing is filled from memory.

## Steps

1. Fetch the prices and keep the summary JSON:
   `python scripts/prices.py AMD SPY --start 2016-11-28 --end 2026-11-27 --out-dir <output>/data`
2. Level mode, the rule's stop for a held position:
   `python scripts/atr_stop.py level --csv <output>/data/AMD_daily.csv --entry-date 2026-06-01 --k 3,2,4 --period 22 --out-md <output>/data/amd_level.md --chart <output>/data/amd_level.png --out-json <output>/data/amd_level.json`
   - The first k and period in the lists drive the path table; the others appear in the summary table.
   - If `status` is `stop`, the rule has already exited: report the exit date and price, not a current level.
3. Test mode, per ticker:
   `python scripts/atr_stop.py test --csv <output>/data/AMD_daily.csv --adjust --entries trend:50 --hold 60 --split-date 2021-11-29 --out-md <output>/data/amd_test_trend50.md --chart <output>/data/amd_test_trend50.png --out-json <output>/data/amd_test_trend50.json`
   Repeat with `--entries every:20`, and for SPY. Use `--entries-csv trades.csv` for the user's own entries and `--dump-trades` to inspect single trades.
   Write the JSON with `--out-json` rather than a shell `>`: on Windows PowerShell 5.1, `>` may write a BOM or UTF-16.
4. Copy the script tables verbatim into the template. Read across the grid; do not pick a "best k" from one segment and present it as the answer. A setting is worth naming only if it ranks similarly in both split segments and in both entry rules. Compare "Mean per day held" as well as "Mean": a stopped trade is in the market for fewer days, and the idle days earn 0%.
5. Check (common.md §6): the last close and the ATR match the CSV; the trade count is stated; cells the script marks with `*` (fewer than 30 trades, or fewer than 30 evaluable stop exits for the whipsaw rates) are called fragile in the note. Figures such as ATR as a % of price, the overlap counts and the largest gaps come from the script output (`atr_pct_of_last_close`, `overlap`, `data_check.largest_open_gaps_down`); do not compute them by hand.

What the script does, so you can explain it:
- True range TR = max(H − L, |H − prev C|, |L − prev C|); the first bar's TR is H − L. Wilder ATR seeds with the mean of the first n TRs (including that first bar), then ATR_t = (ATR_{t−1}·(n−1) + TR_t)/n.
- Stop for bar t = max(previous stop, highest anchor through t−1 − k × ATR_{t−1}). It only moves up and uses no data from bar t itself.
- On bar t: if the open is below the stop, the exit is at the open (gap); else if the low touches the stop, the exit is at the stop; otherwise the bar's high is added to the anchor after the low has been checked.
- Entry bar: a close-timed entry has no exit on the entry bar (the stop starts the next session). An open-timed entry (the test default, fill at the next open) has its stop live from the fill: entry − k × ATR of the bar before, or entry × (1 − p) for a fixed stop, checked against that bar's low (touch only, since the fill was the open). This needs ATR on the bar before the entry.
- The fixed stop is entry × (1 − p); the same gap and touch rule applies. Every strategy exits at the close of day H if still open.
- If k × ATR is larger than the anchor, the stop is zero or negative; level mode reports it as "no effective stop".
- MAE uses the lows while the position is held, and the exit price on the exit bar. Whipsaw: after a stop exit, a close above the exit price within W days, on closes only and not counting the exit bar's own close. "Back above entry": a close above the entry price within W days.
- Test output also reports the stdev of trade returns, the mean return per day held (sum of returns / sum of days held), the overlap of entries, and the three largest gaps down.

## Pitfalls

- **The stop is a rule output, not an order.** The real fill can be far worse: daily bars do not show the intraday path, a gap through the stop fills at the open (earnings gaps on single stocks can exceed the whole stop distance), and halts or after-hours news can make it worse still. Never present a level as "place your stop here".
- **Intrabar order is unknowable.** The script never assumes the high came before the low on the same bar. That is conservative for the stop and can understate how far a trade ran up on its exit day.
- **A trailing stop always ends in an exit.** Over 60 days most tight stops are hit (often all of them), so "% stopped" near 100% is normal; compare it with the hold baseline, not with zero.
- **A stop trades return for drawdown.** In a rising sample, no stop usually wins on mean return and loses on worst trade and MAE. Report both sides; neither is "better" without the user's risk preference.
- **Whipsaw needs context.** In an uptrend, almost any exit is followed by a higher close within a month, so the whipsaw rate is high for every stop. "Back above entry" and the hold baseline say more.
- **Grid search overfits.** Eight ATR settings and two fixed stops on one ticker will produce a winner by chance. Use the split segments and the second entry rule as a check, and say how many settings were tried.
- **Overlapping trades.** Any entry rule that can fire again within H bars (every:N with N < H, and trend crossings) produces overlapping trades; `every:20` with H = 60 holds up to three at once, and trend crossings can cluster more. Trades are not independent, and the effective sample is smaller than the trade count. Quote the script's `overlap` figures.
- **Per trade is not per unit of time.** A stopped trade is in the market for a few days and in cash (at 0%) for the rest of the window, while "hold" is invested all 60 days. Mean trade return therefore favours "hold"; show "Mean per day held" next to it and list the cash assumption.
- **Price basis.** With `--adjust` the history is dividend-adjusted, so old levels differ from the prices quoted then; level mode uses unadjusted (split-adjusted only) prices. Do not mix the two in one table.
- **Regime.** ATR rises after a shock, so the same k gives a wider stop just when price is most volatile. A level printed today depends on today's ATR, and it will move.
- **Survivorship.** One ticker that is still listed and rose a lot over the decade is a favourable sample for "hold". Say so for single-stock tests.

## Output template

Write `<output>/<YYYY-MM-DD>_<TICKER>_atr-stop.md` (Chinese) and/or `.en.md` (English). Tables come from the script's `--out-md` files.

### English

```markdown
# <TICKER> ATR trailing stop - <date>

**What was asked:** <one line>

## Result
<2-4 sentences: today's rule level (or the rule's exit) and the main trade-off seen in the test, with trade counts. No advice.>

### Rule level (applies to the session after <last bar date>)
<level table from the script>
<path table, last rows>

### Test: ATR stop vs no stop vs fixed stop (<entries>, H = <H> days, <n> trades)
<all-trades table; then the two split segments; then the robustness run, condensed to the all-trades table>

## Assumptions
| Assumption | Value | Chosen by |
| --- | --- | --- |
| ATR method / period / k grid | ... | user / Claude |
| Anchor, fill, entry-bar stop timing, horizon, fixed stops, whipsaw window, cost, dividend adjustment, split date | ... | ... |
| Cash while flat | 0% (no interest) | ... |
| Level-mode entry date and price | ... | ... |

## What this does not tell you
<specific to this run: gap risk seen, sample size and fragile cells, overlap (script counts), per-trade vs per-day comparison, survivorship, regime of the last year, intraday path unknown>

## Sources
| Id | Source | Period | URL | Retrieved |
| --- | --- | --- | --- | --- |
| S1 | Yahoo Finance chart API, <TICKER> daily OHLCV (Market data) | ... | ... | ... |

## Notice
Research and scenario analysis from public data. Not investment advice, not a recommendation to buy or sell, and not a price target. Backtests and scenarios are not forecasts.
```

### 中文

```markdown
# <TICKER> ATR 追踪止损 - <日期>

**问题：** <一句话>

## 结果
<2-4 句：规则当前止损位（或规则已触发的离场），回测中看到的主要取舍，注明交易笔数。不给建议。>

### 规则止损位（适用于 <最后一根K线日期> 之后的交易日）
<脚本输出的止损位表>
<路径表，最后几行>

### 回测：ATR 止损 vs 不止损 vs 固定止损（<入场规则>，持有上限 <H> 日，<n> 笔）
<全部交易表；两个分段表；稳健性检验只保留全部交易表>

## 假设
| 假设 | 取值 | 设定者 |
| --- | --- | --- |
| ATR 方法 / 周期 / k 网格 | ... | 用户 / Claude |
| 锚点、成交方式、入场当日止损时点、持有上限、固定止损、反抽窗口、成本、股息调整、分段日期 | ... | ... |
| 空仓期间现金 | 0%（无利息） | ... |
| 止损位模式的入场日期与价格 | ... | ... |

## 这份分析不能告诉你什么
<针对本次：跳空风险、样本量与脆弱单元格、交易重叠（脚本统计）、按笔与按持有日比较、幸存者偏差、近一年的波动状态、日内路径未知>

## 来源
| 编号 | 来源 | 期间 | 链接 | 获取日期 |
| --- | --- | --- | --- | --- |
| S1 | Yahoo Finance chart API，<TICKER> 日线 OHLCV（行情数据） | ... | ... | ... |

## 声明
基于公开资料的研究与情景分析，不是投资建议，不是买卖推荐，也不是目标价。回测与情景都不是预测。
```

Table headers may stay in English in the Chinese note when they are copied from the script, or be translated; keep the numbers identical.
