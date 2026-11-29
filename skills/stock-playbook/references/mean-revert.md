# Play 2: mean-revert — mean-reversion backtest with stop-loss and take-profit

Test whether "buy the stretch below the average, sell the snap back" survived real daily prices, costs and an honest out-of-sample period. The script does all the arithmetic; your job is to pick sensible inputs, run it, and explain what the numbers can and cannot support.

## When to use

- "Backtest a mean reversion strategy on X", "does buying dips below the 20-day work on SPY", "RSI(2) with a stop", "回测均值回归", "加止损止盈回测".
- The user wants one rule tested on one ticker's daily bars. Not for intraday rules (daily bars cannot order intrabar events), portfolios of many tickers, or trailing stops on their own (that is `atr-stop`).

## Inputs

Required: one ticker (or a daily OHLCV CSV the user supplies).

Defaults (say each one back to the user as an assumption; change only if asked):

| Input | Default | Flag |
| --- | --- | --- |
| Period | ~10 years of daily bars to the latest close | `prices.py --start/--end` |
| Signal | z-score of close vs 20-day SMA, entry z <= -2.0, exit z >= 0 | `--signal zscore --sma 20 --entry-z 2 --exit-z 0` |
| Alternative signal | RSI(2) Wilder, entry <= 10, exit >= 70 | `--signal rsi --rsi-period 2 --rsi-entry 10 --rsi-exit 70` |
| Trend filter | off | `--trend-sma 200` |
| Side | long only | `--side long|short|both` |
| Stop / target | 2 x ATR(14) stop, 3 x ATR(14) target | `--stop-atr/--tp-atr`, or `--stop-pct/--tp-pct` in %; 0 disables |
| Max holding | 10 bars (entry bar = 1); the time exit is decided on the 10th close and fills at the next open, and `bars_held` then shows 10 | `--max-hold`, 0 = none |
| Costs | 5 bps per side commission/fees + 5 bps per side slippage (each capped at 1000 bps) | `--cost-bps --slippage-bps` |
| Risk-free | 0 (Sharpe only) | `--rf 0.04` |
| Out-of-sample | last 30% of bars | `--split 0.7` or `--split 2023-01-01` |
| Grid | off; only if the user asks for a parameter search, and keep it small (<= ~20 combos) | `--grid "sma=10,20,50;entry_z=1.5,2,2.5"` (needs `--split`) |
| Benchmark | SPY over the same dates | `--benchmark-csv` |

Why these defaults: the 20-day z-score is the textbook mean-reversion statistic; ATR-based levels scale with the ticker's own volatility, so one default works for SPY and AMD alike; 10 bps per side (20 bps round trip) is cheap but not free for liquid US names.

## Data

- Prices: `scripts/prices.py` (common.md §1.3, Yahoo public chart endpoint). OHLC are split-adjusted, not dividend-adjusted; `adj_close` is used only for the total-return buy-and-hold line. Cite the printed URL and retrieval date as Market data.
- Cross-check the last few weeks of OHLC with a read-only quote tool if one is available (for example moomoo `history-kline`), and record the match.
- No fundamentals or filings are needed. Never patch a missing bar from memory; a gap means the script fails (or drops the row with `--drop-incomplete`, which you must report).

## Steps

1. Fetch the ticker and SPY into `<output>/data/`:
   `python scripts/prices.py AMD SPY --start 2016-11-28 --end 2026-11-27 --out-dir <output>/data`
2. Run the default rule with an out-of-sample split. The command is one line so it works in bash and in Windows PowerShell; write the JSON with `--out-json` (plain UTF-8), not with shell `>`, which in PowerShell writes a BOM or UTF-16 that `json.load` rejects:
   ```
   python scripts/mean_revert.py --csv <output>/data/AMD_daily.csv --benchmark-csv <output>/data/SPY_daily.csv --split 0.7 --out-json <output>/data/AMD_result.json --out-md <output>/data/AMD_result.md --equity-csv <output>/data/AMD_equity.csv --trades-csv <output>/data/AMD_trades.csv --chart <output>/data/AMD_equity.png
   ```
   - Parameter search (only if the user asked for one): add `--grid "sma=10,20,50;entry_z=1.5,2,2.5"`. Then also run the command above without `--grid` (to `AMD_default_result.json` etc.) and report the un-searched default rule out-of-sample as a context row, so the reader sees what the search changed. Mark the grid as "user request" (or "writer's choice") in Assumptions, never as a default.
   - RSI(2) variant: add `--signal rsi --trend-sma 200` (Connors-style filter); with a grid use e.g. `rsi_entry=5,10`.
3. Read the JSON: `params` (the parameters actually used, i.e. the grid winner if a grid ran), `grid.combinations_tried`, each segment's `strategy`, `benchmarks`, `exit_reasons`, `ambiguous_bars`, `last_bar_signal`, `warnings`, and `data.*.sha256`. Reproduce from the saved CSV, whose hash you record; a fresh Yahoo download can differ slightly in `adj_close` and will change the hash.
4. Write the note from the template below. Lead with the **out-of-sample** row; the in-sample row is context, not evidence. Copy numbers verbatim.
5. Check per common.md §6. In particular: number of trades stated, grid count stated, out-of-sample compared with both buy-and-hold lines, warnings carried over.

Rules the script enforces (state them in Assumptions, do not re-implement them): signal on bar t close, entry at bar t+1 open; stop/target levels from the entry bar's open (ATR as of the signal bar); checked against high/low from the entry bar on; a gap through the stop fills at the open (`stop_gap`), and so does a gap through the target (`target_gap`); a bar touching both levels counts as stop-first and as an ambiguous bar; signal and time exits fill at the next open; each segment starts flat, so a signal on the in-sample's last bar is dropped (`last_bar_signal`); open trades close at the segment's last close (`end_of_period`, a mark rather than an exit); ATR is Wilder; `bars_held` does not count a bar whose open is the exit fill; one position, 100% of equity, flat cash earns 0.

## Pitfalls

- **In-sample is not a result.** With a grid, the in-sample winner is the best of N tries and is biased upward. Report N and judge the rule out-of-sample only. Do not re-run the grid after looking at out-of-sample numbers; that turns the test set into a training set.
- **Few trades.** A 2-sigma rule on daily bars often fires only a handful of times a year; check `trades`. Under 30 trades the win rate and profit factor can flip with two trades; say so.
- **Low exposure flatters vol and drawdown.** A rule in the market 7% of the time will show low volatility. Compare CAGR and Sharpe with buy-and-hold, and mention exposure next to them.
- **Daily bars cannot order intrabar events.** That is why both-touched bars assume the stop first. If `ambiguous_bars` is large relative to trades, results depend on this assumption; say so.
- **Stops gap.** On news days the fill is the open, not the stop level (`stop_gap`). Single-stock results are dominated by a few such days; name the worst ones.
- **Re-entry after a stop.** The rule may re-enter on the next open if the z-score is still extreme (falling knives). That is part of the tested rule; point it out when the trade list shows stop / re-entry pairs.
- **Dividends.** OHLC are not dividend-adjusted, so the strategy earns no dividends while the total-return buy-and-hold line does. Compare like with like, and note the gap for high-yield names. Ex-dividend drops in unadjusted OHLC can trigger z-score entries and stops on their own; check entries that fall on ex-dates.
- **Shorts (`--side short|both`).** No borrow fee is modelled and no dividend is charged to the short, so short results on dividend payers are biased upward. Say so whenever shorts are on.
- **Profit factor is on % returns.** Profit factor and average win/loss use per-trade % returns (sum of wins / |sum of losses|), not currency P&L; with 100% compounding the dollar ratio differs. A zero-return trade counts as neither a win nor a loss; with no losing trade, profit factor is n/a.
- **Warm-up.** The first `sma` (or ATR, trend) bars cannot trade but buy-and-hold is invested; fine for 10 years, distorting for short samples.
- **Survivorship and selection.** Testing on a stock picked because it went up a lot (AMD) tells you about that path, not about the rule in general.

## Output template

Write `<output>/<YYYY-MM-DD>_<TICKER>_mean-revert.md` (Chinese) and/or `.en.md` (English). Plain Markdown tables only.

### English

```markdown
# {TICKER} — mean-reversion backtest with stop-loss and take-profit ({START} to {END})

> Backtest from public daily prices. Not investment advice, not a recommendation, and not a forecast.

**What was asked:** {one line}

## Result
Out-of-sample ({OOS_START} to {OOS_END}, {N_OOS} trades): CAGR {x}% vs {TICKER} buy-and-hold {y}% and SPY {z}%; Sharpe {s}; max drawdown {d}%; exposure {e}%. {One sentence: did the rule beat, match or trail buy-and-hold out-of-sample, and on what metric.}

| Metric | Strategy (IS) | Strategy (OOS) | {TICKER} B&H (OOS, price) | {TICKER} B&H (OOS, total return) | SPY B&H (OOS, total return) |
| --- | --- | --- | --- | --- | --- |
| Total return / CAGR / Ann. vol / Sharpe / Max DD | ... | ... | ... | ... | ... |

| Trade statistic | In-sample | Out-of-sample |
| --- | --- | --- |
| Trades / Win rate / Avg win / Avg loss / Profit factor / Exposure / Avg bars held / Ambiguous bars / Exit reasons | ... | ... |

Parameter search: {N} combinations tried on in-sample only; chosen {combo} by in-sample Sharpe. Un-searched default rule out-of-sample for context: CAGR {x}%, Sharpe {s}, {n} trades (Backtest). (Or: "No parameter search.")
Largest out-of-sample losses: {dates, reason, return} (Backtest).

## Assumptions
| Assumption | Value | Chosen by |
| --- | --- | --- |
| Signal, thresholds, stop/target, max hold, costs, slippage, split, rf, side, execution rules | ... | user / default |

## What this does not tell you
{3–5 run-specific limits: trade count, grid bias, exposure, gap-driven losses, dividends, single path.}

## Sources
| Id | Source | Period | URL | Retrieved |
| --- | --- | --- | --- | --- |
| S1 | Yahoo chart API, {TICKER} daily OHLCV (Market data), sha256 {..} | ... | ... | ... |

## Notice
Research and scenario analysis from public data. Not investment advice, not a recommendation to buy or sell, and not a price target. Backtests and scenarios are not forecasts.
```

### 中文

```markdown
# {TICKER}｜带止损止盈的均值回归回测（{START} 至 {END}）

> 基于公开日线数据的回测，不是投资建议，不是买卖推荐，也不是预测。

**问题：** {一句话}

## 结果
样本外（{OOS_START} 至 {OOS_END}，{N_OOS} 笔交易）：年化收益 {x}%，{TICKER} 买入持有 {y}%，SPY {z}%；夏普 {s}；最大回撤 {d}%；持仓时间占比 {e}%。{一句话：样本外是否跑赢、持平或落后于买入持有，指的是哪个指标。}

| 指标 | 策略（样本内） | 策略（样本外） | {TICKER} 买入持有（样本外，价格） | {TICKER} 买入持有（样本外，含分红） | SPY 买入持有（样本外，含分红） |
| --- | --- | --- | --- | --- | --- |
| 总收益 / 年化 / 年化波动 / 夏普 / 最大回撤 | ... | ... | ... | ... | ... |

| 交易统计 | 样本内 | 样本外 |
| --- | --- | --- |
| 交易数 / 胜率 / 平均盈利 / 平均亏损 / 盈亏比（profit factor） / 持仓占比 / 平均持有K线数 / 歧义K线 / 离场原因 | ... | ... |

参数搜索：仅在样本内试了 {N} 组，按样本内夏普选出 {combo}。未经搜索的默认规则在样本外作对照：年化 {x}%，夏普 {s}，{n} 笔交易（回测）。（或：“未做参数搜索。”）
样本外最大几笔亏损：{日期、原因、收益}（回测）。

## 假设
| 假设 | 取值 | 由谁设定 |
| --- | --- | --- |
| 信号、阈值、止损止盈、最长持有、费用、滑点、切分点、无风险利率、方向、成交规则 | ... | 用户 / 默认 |

## 这份结果不能说明什么
{三到五条针对本次运行的局限：交易数、参数搜索偏差、持仓占比、跳空亏损、分红、单一路径。}

## 来源
| 编号 | 来源 | 期间 | 链接 | 获取日期 |
| --- | --- | --- | --- | --- |
| S1 | Yahoo chart API，{TICKER} 日线 OHLCV（行情数据），sha256 {..} | ... | ... | ... |

## 说明
基于公开资料的研究与情景分析，不是投资建议，不是买卖推荐，也不是目标价。回测与情景都不是预测。
```
