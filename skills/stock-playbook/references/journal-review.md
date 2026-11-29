# journal-review: what losing trades have in common

Play 10. Read the user's own trade log, measure it with a fixed script, and show where the losses cluster and which behavioural patterns the log is consistent with.

Memory of one's own trading is selective: the big loss is remembered, the twenty small ones after a loss are not. The script counts every trade the same way, attaches a sample size and an interval to every rate, and refuses to interpret small groups. Behavioural checks say "pattern consistent with ...", never "you have ...": a journal shows what happened, not why, and each pattern has innocent explanations that the output lists.

## When to use

- "Review my trades", "what do my losing trades have in common", "am I revenge trading", "复盘交易日志", "我亏钱的交易有什么共同点".
- The user has, or can export, a CSV of closed trades or of executions (fills).
- Not for judging a strategy's edge from a backtest (use mean-revert or atr-stop), and not for live positions.

## Inputs

| Input | Default | Notes |
| --- | --- | --- |
| Journal CSV | required | Trades in the canonical schema, or broker fills with `--fills`. Ask for the file path; never ask the user to paste the whole journal into a web tool. |
| Column map | none | `--map map.json` when headers differ (see the script docstring). Build it from the header row; confirm the side values and time format with the user if unclear. |
| Fills grouping | `episode` | One trade per flat-to-flat position. `lot` makes one trade per FIFO lot piece, which inflates counts when the user scales in or out. |
| Revenge window | 30 min | `--revenge-minutes`. |
| Smallest interpreted group | 10 trades | `--min-group`. Raise it for large journals; never lower it below 10 to "find something". |
| Stop tolerance | 0.10 R | `--stop-tolerance`: slippage allowed before an exit counts as beyond the stop. |
| Target tolerance | 0.05 | `--target-tolerance`: a winner within this fraction of the target distance counts as reaching it. |
| Encoding | UTF-8 | `--encoding cp1252` / `gbk` for a broker export that is not UTF-8. The script refuses a non-UTF-8 file rather than guessing. |
| Day cutoff | 3 | `--day-cutoff`: trades after this number in a day are compared with the first ones. |
| Size-up ratio | 1.25 | `--size-up`: notional vs the prior trade that counts as an increase. |
| Bootstrap | 2000 resamples, seed 7 | Same seed, same intervals. `0` turns intervals off (values 1-19 are refused); then the disposition, revenge and overtrading checks cannot confirm a pattern and report `insufficient_data` when their point estimates cross the threshold. |
| Name, folder, language | `JOURNAL`, `./stock-playbook/`, user's language | The name goes in the file name; do not use the user's or the account's name. |

Canonical trade columns: `trade_id, symbol, side, entry_time, entry_price, exit_time, exit_price, quantity, fees`, optional `setup` (or `tag`), `planned_stop`, `planned_target`, `notes`, `currency`. `side` is the entry side. Times are used as written, without time-zone conversion. Numbers may use `1,234.50` thousands separators; a decimal comma (`10,5`) is refused, so convert European exports first. Fills columns: `symbol, side (buy/sell), time, price, quantity`, optional `fees, setup, planned_stop, planned_target, currency`.

## Data

The only data source is the user's file. common.md §1 still applies: every number in the note comes from that file through the script, and nothing is filled in from memory or "typical trader" figures.

- **Source id.** `[S1]` is the journal: file name, row count, period covered and the SHA-256 that the script prints (of the raw file bytes, the same value `sha256sum` or `Get-FileHash` gives), so a later run can prove it used the same file. The script prints the file name, never the full path.
- **Labels (common.md §2).** common.md has no label for user-supplied records, so this play adds one: the journal's own fields are "Journal (user data)". Everything the script derives is "Calculation". Thresholds are "Assumption", chosen by you unless the user changed them. Tag each section with its source and label, e.g. `[S1, Calculation]`.
- **Privacy (common.md §8).** The journal stays local. Do not upload it, send it to a web tool, or paste its rows into a search. Quote aggregate statistics in the note, not raw rows, unless the user asks. Save the input under `<output>/data/` only if that folder is the user's own local folder; otherwise record the name and SHA-256 and leave the file where it is. Never look in the user's other projects, mailboxes or accounts for a journal they did not hand you.
- **Broker exports.** Check the time zone of the export, whether fees are per side or round trip, whether quantity is signed, and whether option quantity needs a multiplier. Put the answers in Assumptions.
- **Planned stops and targets** are useful only if they were written down before entry. Ask. Stops typed in afterwards make R and the stop check look better than reality.

## Steps

1. **Look at the header row and five rows** (locally). Decide trades vs fills, write `map.json` if needed, and note the time zone, the fee convention and the currency.
2. **Run the review.** One line, any shell (`--out-json` writes UTF-8 without a BOM; avoid a shell `>`, which in PowerShell 5.1 writes UTF-16):

   `python <skill-dir>/scripts/journal_review.py review <output>/data/journal.csv --out-md <output>/data/review_tables.md --chart <output>/<YYYY-MM-DD>_<NAME>_journal-review.png --trades-out <output>/data/trades_normalised.csv --out-json <output>/data/review_output.json`

   Fills: add `--fills` (and `--fills-mode lot` only if the user wants lot-level trades). Mapped headers: add `--map <output>/data/map.json`. Changed thresholds go on the same line and into Assumptions.
3. **Read `warnings` first.** Open positions excluded, blank fees read as 0, stops on the wrong side, date-only times, bootstrap off, fewer than 30 trades. If a warning means the input was misread, fix the map or file and run again; say what you changed.
4. **Read the result in this order:** summary (win rate with its Wilson interval, expectancy with its bootstrap interval, profit factor, payoff ratio, drawdown), R-multiple, the six pattern checks, the loser profile, then the group tables.
5. **Write the note** from the template below, copying figures verbatim from the JSON or `review_tables.md`. For each pattern use the script's `statement`, its `n`, and one or two of its `other_explanations`.
6. **Check** per common.md §6: the headline numbers match the JSON, every `insufficient_data` check is reported as not interpreted, every `within_noise` check is reported as within noise (not as a finding), no sentence diagnoses the person.

To test the play without a real journal: `python <skill-dir>/scripts/journal_review.py synth --out-trades syn.csv --out-fills syn_fills.csv --out-truth syn_truth.json` writes a labelled SYNTHETIC journal with six planted patterns; with the default seed (20261129) the review flags all six. Other seeds can miss the overtrading or revenge check (see below).

## How the checks work (so you can explain them)

| Check | Compares | Flag rule (defaults) |
| --- | --- | --- |
| Disposition effect | median hold of losers vs winners | ratio >= 1.5 and bootstrap 95% interval of the ratio above 1. A holding-time proxy, not the realisation-rate (PGR/PLR) measure, which needs open positions that a closed-trade log does not have; stop and target distances also shape hold times. Not run on date-only journals. |
| Revenge trading | trades entered <= 30 min after a losing exit vs all others | lower mean P&L, win rate >= 5 points lower, and the bootstrap 95% interval of the difference in mean P&L below 0. Not run on date-only journals. |
| Size after losses | share of trades >= 1.25x prior notional, after a loss vs after a win | >= 10 points higher after a loss |
| Stop discipline | exits worse than the planned stop by > 0.10 R | >= 3 breaches and >= 10% of losing trades with a stop |
| Overtrading | trades after #3 of the day vs trades 1-3 | lower mean P&L, win rate >= 5 points lower, and the bootstrap 95% interval of the difference in mean P&L below 0 |
| Cutting winners early | winners' exit distance / planned target distance | median < 0.7 and fewer than half reach the target (within 0.05 of it) |

Status values: `pattern_consistent` (rule met, including its interval), `within_noise` (point estimates cross the threshold but the interval does not exclude "no difference": report it as "leans that way, within noise", not as a finding), `not_observed`, `insufficient_data` (too few cases on either side, date-only times for a time-based check, or the interval was needed but bootstrap was off).

"Prior trade" means the last trade closed before this one was entered, on any symbol: that is what the trader knew at entry. A trade that closes at the exact entry minute counts only if it was entered earlier, so zero-duration or date-only rows never see each other's outcome. Each check needs at least `--min-group` cases (and, for comparisons, at least `--min-group` comparison trades), else it reports `insufficient_data`.

On 100 seeded 300-trade journals with no planted effect, revenge was flagged 3 times and overtrading 2 times (about 17 each were `within_noise`). On 40 planted synthetic seeds, revenge was found in 34 and overtrading in 21: the interval requirement costs power when only about 40 trades fall in the tested set. "Not observed" never proves absence.

## Pitfalls specific to this play

- **Holding time is partly an outcome.** If losers are held longer, the long-hold bucket fills with losers by construction. Report the holding-time table as a consequence of the disposition check, not as a separate cause.
- **Many groups, some look bad by chance.** About thirty groups are tested (`loser_profile_info.groups_tested`), each with an uncorrected 95% interval against the overall loss rate, which includes the group itself. A group is a candidate only with n >= 10 and `ci_excludes_overall`, and even then, with about 29 groups, one or two can stand out by chance in a journal with no real effect. Treat a single standing-out group as a lead to check, not a finding. The script lists the top 10 by lift; `loser_profile_truncated` says whether more were cut. In the synthetic example, Tuesday has a 32.8% win rate with nothing planted.
- **Bootstrap intervals assume independent trades.** They resample trades one by one; same-day and post-loss clustering, which this play looks for, makes them too narrow. Read every interval as approximate.
- **Patterns overlap.** Revenge re-entries, late-day trades and overtrading days are often the same trades. Say so when two flagged checks share trades rather than adding them up.
- **Notional is not risk.** The size check uses entry price x quantity. With planned stops, also read the R table; a bigger position with a tighter stop can carry the same risk.
- **The size baseline is the prior trade.** If loss rates differ by size bucket, regression to the mean moves the after-loss ratio without any sizing decision: small positions losing more often push it up, large ones losing more push it down. Compare with the size-bucket loss rates before reading the check.
- **The journal is what was logged.** Missing trades (forgotten, deleted, other accounts) bias everything. Ask whether the file is complete.
- **Fills grouping changes counts.** Lot mode can turn 300 positions into 450 trades and lower the win rate. Use episode mode unless the user asks.
- **Time zones and half days.** Hour-of-entry uses the journal's clock. A UTC export puts the US open at 14:30 or 13:30. Day boundaries (overtrading, weekday) also follow the journal's clock, so a UTC export splits the day at 19:00/20:00 ET; convert it to exchange time first.
- **Date-only journals.** With no times, the hour and holding-time tables mean nothing and the disposition and revenge checks are not run (`insufficient_data`).
- **Encodings and decimal commas.** A non-UTF-8 export (cp1252, GBK) is refused with a message; rerun with `--encoding`. A decimal comma is refused rather than read as a thousands separator.
- **Under 30 trades** every statistic is fragile; under 10 in a group nothing is interpreted. Say both plainly.
- **Language.** "Pattern consistent with revenge trading", never "you revenge trade", "you lack discipline" or a psychological label. No advice on what size to trade next.

## Output template

Plain Markdown tables. Copy numbers from the script; replace `{...}`.

### English (`<YYYY-MM-DD>_<NAME>_journal-review.en.md`)

```markdown
# {NAME} — trading journal review ({FIRST_ENTRY} to {LAST_EXIT})

> Review of the user's own trade log with the stock-playbook journal-review script. Patterns are described, not diagnosed. Not investment advice.

**What was asked:** {one line}

**Result in brief:** {2-3 sentences: n trades, win rate (CI), expectancy (CI), profit factor; which checks are pattern-consistent; where losses cluster.}

## Summary [S1, Calculation]
| Metric | Value |
| --- | --- |
(trades, wins / losses / scratches, win rate and Wilson 95% CI, net P&L, fees, expectancy and bootstrap CI, avg win, avg loss, payoff ratio, profit factor, max drawdown, mean R and CI, longest loss streak)

## Behavioural pattern checks [S1, Calculation]
| Check | Status | n | Evidence | Other explanations |
| --- | --- | --- | --- | --- |
(one row per check; status = pattern consistent / within noise / not observed / not interpreted (sample too small or no interval))

## What losing trades have in common [S1, Calculation]
(say how many groups were tested, how many are listed, and how many could stand out by chance)
| Dimension | Group | n | Loss rate (95% CI) | Elsewhere | Lift | Stands out? |
| --- | --- | --- | --- | --- | --- | --- |
(two or three sentences on overlap and confounding)

## Group tables
(setup, side, size, hour, weekday, holding time; mark groups under {MIN_GROUP} trades "not interpreted")

## Assumptions
| Assumption | Value | Chosen by |
| --- | --- | --- |
(time zone, fee convention, fills grouping, every threshold, bootstrap seed)

## What this does not tell you
(specific to this run: completeness of the log, whether stops were pre-planned, overlaps, small groups, that a pattern is not a cause)

## Sources
| Id | Document | Period | Location | Retrieved |
| --- | --- | --- | --- | --- |
| S1 | {file name}, {rows} rows, SHA-256 {first 16 hex} | {first entry} to {last exit} | local file (not uploaded) | {run date} |

## Notice
Research and scenario analysis from public data. Not investment advice, not a recommendation to buy or sell, and not a price target. Backtests and scenarios are not forecasts. No public data was used here: the figures come from the user's own trade log, and this is not personal financial advice.
```

### 中文（`<YYYY-MM-DD>_<NAME>_journal-review.md`）

```markdown
# {NAME}｜交易日志复盘（{FIRST_ENTRY} 至 {LAST_EXIT}）

> 用 stock-playbook 的 journal-review 脚本复盘用户自己的交易记录。这里描述的是记录中的模式，不是诊断，也不是投资建议。

**问题：** {一句话}

**结论摘要：** {两三句：交易笔数、胜率（区间）、期望值（区间）、利润因子；哪些检查"与某模式一致"；亏损集中在哪里。}

## 汇总 [S1，计算]
| 指标 | 数值 |
| --- | --- |
（笔数、盈／亏／平、胜率及 Wilson 95% 区间、净盈亏、费用、期望值及 bootstrap 区间、平均盈利、平均亏损、盈亏比、利润因子、最大回撤、平均 R 及区间、最长连亏）

## 行为模式检查 [S1，计算]
| 检查 | 状态 | 样本 | 证据 | 其他可能解释 |
| --- | --- | --- | --- | --- |
（每项一行；状态＝与该模式一致／在噪声范围内／未观察到／未解读（样本不足或无区间））

## 亏损交易的共同点 [S1，计算]
（说明检验了多少分组、列出多少、仅凭偶然可能有几个显得突出）
| 维度 | 分组 | 笔数 | 亏损率（95% 区间） | 其余 | 提升倍数 | 是否突出 |
| --- | --- | --- | --- | --- | --- | --- |
（两三句说明重叠与混杂）

## 分组表
（策略、方向、仓位、入场小时、星期、持仓时长；不足 {MIN_GROUP} 笔的分组标"未解读"）

## 假设
| 假设 | 取值 | 由谁设定 |
| --- | --- | --- |

## 本分析不能说明什么
（针对本次：记录是否完整、止损是否事先计划、各检查的重叠、小样本分组、模式不等于原因）

## 来源
| 编号 | 文件 | 期间 | 位置 | 读取日期 |
| --- | --- | --- | --- | --- |
| S1 | {文件名}，{行数} 行，SHA-256 {前 16 位} | {首笔入场} 至 {末笔出场} | 本机文件（未上传） | {运行日期} |

## 说明
基于公开资料的研究与情景分析，不是投资建议，不是买卖推荐，也不是目标价。回测与情景都不是预测。本文未使用公开资料：数字来自用户自己的交易记录，本文不是个人理财建议。
```

The notice is the shared common.md wording, whose "from public data" does not fit this play. Until common.md has a variant for user-data runs, you **must** add this sentence after it: "No public data was used here: the figures come from the user's own trade log, and this is not personal financial advice." / "本文未使用公开资料：数字来自用户自己的交易记录，本文不是个人理财建议。"
