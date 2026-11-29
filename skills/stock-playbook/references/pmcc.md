# Play 8: pmcc (poor man's covered call / call diagonal)

Design a diagonal spread from a real option chain: one long deep-in-the-money, long-dated call plus one short out-of-the-money, near-dated call. The script screens the chain, then shows each candidate's debit, max loss, breakeven, P/L at the short expiry, greeks, dividend risk and a comparison with 100 shares. Research only: never place, stage or preview an order, even as a "test".

## When to use

- "PMCC on AMD", "diagonal spread on SPY", "poor man's covered call", "穷人备兑", "对角价差".
- Someone wants covered-call-like exposure with less capital and asks what the structure looks like on a real chain.
- Not for: a directional view (use stock-signal), naked or credit strategies, or anything that needs an order ticket.

## Inputs

Required:
- **Underlying** (US stock or ETF).
- **An option chain** with expiry, strike, type, bid, ask for both the long-dated and the near-dated calls, plus the underlying price, the quote timestamp and the source. Without a real chain, the play can only demonstrate the method (see Pitfalls).
- **Risk-free rate** (decimal, continuous). The script refuses to run without it, because it moves every long-dated price.

Defaults (say them in the output; the user can change any):

| Rule | Default | Flag |
| --- | --- | --- |
| Long leg delta | 0.75 to 0.85 | `--long-delta 0.75 0.85` |
| Long leg days to expiry | >= 180 (~6 months) | `--long-min-days 180` |
| Short leg delta | 0.20 to 0.35 | `--short-delta 0.20 0.35` |
| Short leg days to expiry | 20 to 60 | `--short-days 20 60` |
| Max bid-ask spread | 10% of mid | `--max-spread-pct 10` |
| Min open interest | 100 | `--min-oi 100` |
| Quote quality | flag a leg quoted > 30 min from the underlying quote or the other leg, outside 09:30-16:00 ET, or with no volume | `--max-quote-age-min 30`, `--reject-stale` drops such legs |
| IV used in Black-Scholes | solved from the mid; a leg whose mid has no BS solution is rejected in screening | `--iv-source mid` (or `chain`, which flags the model-vs-mid gap) |
| Pair rule | short strike > long strike + mid debit | `--keep-unsafe` keeps and flags failures |
| Ranking | P/L at short expiry if price unchanged, as % of debit | `--sort flat_return/breakeven/debit/cushion` |
| Dividends | none | `dividends` list or `--div-yield`, not both |

WHY the pair rule: if the short call is assigned, you exercise or sell the long call and receive the strike width. If the width is smaller than what you paid, a big rally or an assignment ends in a loss of about debit - width, which defeats the structure. The pair rule does not set the max loss; that is bounded by the debit either way.

## Data (common.md §1, §2)

| Input | Where it comes from | Label |
| --- | --- | --- |
| Option quotes, IV, delta, OI, volume | Read-only moomoo quote tool: `moomoo option-data US.<T> --view expiration`, `moomoo option chain US.<T> --start D --end D` (contract list only), then `moomoo snapshot <codes...>` (bid, ask, IV in %, delta, OI, update_time in ms). Or a broker / exchange CSV the user supplies. | Market data, with timestamp |
| Underlying price | `moomoo quote US.<T>` (`data_time` is Unix ms; convert to New York time) and cross-check with `scripts/prices.py <T> --range 1mo` | Market data |
| Rate | 13-week T-bill `^IRX` via `scripts/prices.py ^IRX --range 1mo`. It is a discount yield: pass it as `--rate-from-discount-yield <close>` so the script converts it to a continuous rate (4.153 -> 0.0423), and say that a 13-week rate is applied to a longer leg. Or the user's number with `--rate` | Market data / Calculation |
| Dividends | Company IR dividend announcements, or the dividend events in Yahoo's chart endpoint; ex-date and amount | Reported / Market data |
| Earnings date | Company IR press release; if not announced, say "not announced" rather than guessing | Reported |

Save the raw snapshot JSON and the converted chain under `<output>/data/`. Every quote in the output carries its date and time; option quotes after a half-day or at the close are often wider than intraday quotes, so say when they were taken. The converter keeps each contract's `update_time` as `quote_time_utc`; the script reports it per leg and flags stale legs.

## Steps

1. **Get the chain.** Pick expiries that cover both windows (for example the 20-60 day monthlies and two or three expiries 6-12 months out). Fetch calls over a strike range that covers delta 0.15-0.90. Save the raw JSON. Never fill a missing bid, ask or OI; leave it null.
2. **Convert** (moomoo only):
   `python scripts/pmcc.py from-moomoo <output>/data/<T>_option_snapshots_raw.json --out <output>/data/<T>_chain_<DATE>.json --underlying <T> --source "moomoo CLI read-only snapshot, queried <DATE>"`
   For a CSV, skip this; pass `--spot --valuation-date --quote-time --source --underlying` to `analyze`.
3. **Add dividends and earnings** to the chain JSON (`dividends: [{ex_date, amount}]`, `earnings_dates: [...]`) when they exist and are sourced.
4. **Screen:**
   `python scripts/pmcc.py analyze <output>/data/<T>_chain_<DATE>.json --rate-from-discount-yield <IRX close> --top 3 --out-json <output>/data/<T>_pmcc_result.json --out-md <output>/data/<T>_pmcc_tables.md [--chart <output>/<DATE>_<T>_pmcc_pl.png]`
   To study a pair the user names: `--pair 2027-06-17:340 2027-01-15:490` (EXPIRY:STRIKE, long first). Pair mode reports liquidity problems as flags instead of dropping the pair.
5. **Read the filter counts and the quote-quality list.** If no pair passes, report which filter emptied the list (`rejected_for_liquidity` gives reasons). If `liquid_legs_with_quote_issues` is not 0, rerun with `--reject-stale` and report both results. Loosen a rule only if the user agrees, and print the new rule. Any `inputs.warnings` (missing source or quote time) go into the note.
6. **Write the note** with the template below, copying script numbers verbatim. Show the top candidates' summary table, then the full tables for candidate 1, and the flags for all of them.
7. **Check** (common.md §6): spot, the two legs' bid/ask and the rate match the raw files; net debit = long mid - short mid; the assignment cushion is positive; every probability is labelled as a model output.

## Pitfalls specific to this play

- **No real chain, no real answer.** A synthetic chain shows the mechanics only. Label it "SYNTHETIC" in the title and say a real chain is required for real use.
- **Breakeven depends on a model.** At the short expiry the long call still has time value, so the breakeven is not a closed formula. The script values it with Black-Scholes at today's IV and rate. IV usually falls after events and differs across expiries. Quote the script's `iv_shift_scenarios_at_short_expiry` table: by then the short leg has expired, so only the long leg's vega at the short expiry matters (`long_leg_at_short_expiry_if_unchanged.vega_per_pt_per_spread`), roughly 5 x that vega per 5 points, and the breakeven moves by about that / (long delta x 100). Never use today's net position vega for this. State the assumption every time.
- **Max loss is bounded by the debit** (plus fees and exit slippage) for any diagonal with the short expiring first, because at the short expiry the lower-strike long call is worth at least the short call's intrinsic value (barring dividends larger than the strike width before the long expiry), so the spread is never worth less than zero. The pair rule decides whether a big rally or an assignment ends in a loss: if width <= debit, the upside outcome is a loss of about debit - width. Max loss ignores commissions, assignment fees and the cost of closing the long leg at a bad price.
- **Upside is capped, downside is not much smaller than the shares' in % terms.** Show the P/L table next to the 100-share column; on a large rally the spread underperforms the shares.
- **Early assignment.** American calls are assigned early mostly the day before an ex-dividend date when the short call's extrinsic value is below the dividend. The script flags this at today's spot; re-check as spot moves. Black-Scholes prices are European: exact for calls on non-dividend payers, an approximation otherwise.
- **Earnings inside either leg** raise IV before and crush it after. A short leg spanning earnings is a different trade; a long leg spanning it carries event vega.
- **Wide markets.** Natural (worst-side) debit is the realistic entry; mid is optimistic. Show both. The P/L table exits at model value, with no bid-ask on closing either leg (about half the long leg's spread per share at today's widths); say so. Weekly expiries are often too wide.
- **Stale or unsynchronised quotes.** A leg last updated hours before the underlying quote, before 09:30 ET or with no volume was priced against a different spot; its IV and debit can be off by a lot. Report the per-leg quote times and the script's quote flags; re-pull during a full session before relying on numbers.
- **Model vs market.** If a leg's BS value differs from its mid (chain IV, or a mid with no BS solution), the P/L table contains an instant gain or loss; the script reports `model_minus_market_at_entry_per_spread` and flags it.
- **Dividend payers (SPY).** The 100-share column adds the cash dividends with ex-dates up to the short expiry; the spread does not receive them.
- **Delta is not a probability.** Show the short call's BS delta and N(d2) as model outputs ("BS delta 0.28, risk-neutral, lognormal"), never as "a 28% chance".
- **No sizing or entry advice.** Candidates are rule outputs ranked by a stated metric, not recommendations.

## Output template

File names: `<output>/<YYYY-MM-DD>_<TICKER>_pmcc.md` (Chinese) and `.en.md` (English).

### English

```markdown
# {TICKER}: poor man's covered call (call diagonal) candidates from the {QUOTE_DATE} chain

> Research and scenario analysis from public data. Not investment advice. No orders were placed or staged.

**What was asked:** {one line}

## Result
Quotes: {SOURCE} [S1], underlying {SPOT} at {QUOTE_TIME_NY}. Rate {RATE} [S2]. {n} calls screened; {k} pairs passed.

| Filter step | Count |
| --- | --- |

| # | Long leg | Short leg | Debit mid (Calculation) | Debit natural (Calculation) | Width - debit (Calculation) | Breakeven at short expiry, mid (Scenario: BS, IV unchanged) | P/L if unchanged (Scenario) | Short BS delta (Calculation: BS model output) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |

### Candidate 1 in detail
(leg table with bid/ask labelled Market data and the per-leg quote time, economics table, IV-shift table, P/L table at short expiry with the 100-share column, flags, all from the script; label each figure Market data / Calculation / Scenario; BS delta and N(d2) are Calculation, named as Black-Scholes model outputs)

### Versus buying 100 shares
| | 100 shares | Candidate 1 |
| --- | --- | --- |
| Capital | ... | ... |
| P/L at -10% / 0% / +10% / +20% | ... | ... |
| Delta (shares) | 100 | ... |

## Assumptions
| Assumption | Value | Set by |
| --- | --- | --- |
| Screening rules | ... | default / user |
| Rate | ... | ... |
| IV at short expiry | unchanged from today | method |
| Dividends / earnings | ... | ... |

## What this does not tell you
(run-specific: IV path, earnings, quote quality and time, model limits, fees)

## Sources
| ID | Source | Data | Date / time | URL or command |
| --- | --- | --- | --- | --- |

## Notice
Research and scenario analysis from public data. Not investment advice, not a recommendation to buy or sell, and not a price target. Backtests and scenarios are not forecasts.
```

### 中文

```markdown
# {TICKER}｜穷人备兑（看涨对角价差）候选组合，基于 {QUOTE_DATE} 期权链

> 基于公开资料的研究与情景分析，不是投资建议。没有下单，也没有预置任何订单。

**问题：** {一句话}

## 结果
报价：{SOURCE} [S1]，标的价格 {SPOT}（{纽约时间}）。利率 {RATE} [S2]。共筛选 {n} 个看涨合约，{k} 个组合通过规则。

| 筛选步骤 | 数量 |
| --- | --- |

| # | 长腿 | 短腿 | 净支出（中间价，计算） | 净支出（对手价，计算） | 行权价差 − 净支出（计算） | 短腿到期时盈亏平衡（中间价；情景：BS，IV 不变） | 价格不变时盈亏（情景） | 短腿 BS delta（计算：BS 模型输出） |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |

### 候选 1 明细
（腿明细表（买卖价标为市场数据，并列出每条腿的报价时间）、经济性表、IV 变动情景表、短腿到期时盈亏表（含 100 股对照列）、风险标记，均来自脚本；每个数字标注市场数据／计算／情景；BS delta 与 N(d2) 属于计算，并注明是 Black-Scholes 模型输出）

### 与直接买入 100 股对比
| | 100 股 | 候选 1 |
| --- | --- | --- |

## 假设
| 假设 | 取值 | 设定者 |
| --- | --- | --- |

## 这份分析不能告诉你什么
（针对本次运行：隐含波动率路径、财报、报价质量与时间、模型局限、费用）

## 来源
| 编号 | 来源 | 数据 | 日期／时间 | 网址或命令 |
| --- | --- | --- | --- | --- |

## 声明
基于公开资料的研究与情景分析，不是投资建议，不是买卖推荐，也不是目标价。回测与情景都不是预测。
```
