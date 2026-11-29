# risk-diff — what is new in a 10-K's risk factors, and what it could cost

Play 1. Compare Item 1A (Risk Factors) of a company's latest 10-K with the prior year's, list what is new, removed or substantially rewritten, then put scenario ranges on the EBITDA impact of the risks that matter.

Two things to keep in mind throughout:
- **The diff is mechanical.** It compares words, not meaning. A risk that was merged, split or reworded can show up as "new" or "removed" while saying the same thing. A boilerplate edit can score as "substantially modified". Read every flagged risk in the filing before you write about it.
- **EBITDA impacts are Scenarios built on Assumptions.** Filings almost never size a risk. The low / base / high inputs are yours or the user's, and the output is a range, not a forecast or an expected value.

## When to use

- "What's new in NVDA's 10-K risk factors?", "compare this year's risk factors with last year's", "10-K 新风险", "风险因素有什么变化".
- Before an annual-report review, or when a 10-K lands and you want the delta rather than 40 pages.
- Not for 10-Qs on their own (they usually list only changes), and not for foreign filers on 20-F (Item 3.D); the extractor looks for Item 1A. A later 10-Q's Part II Item 1A is still checked against the latest 10-K (step 5b), because a 10-K-to-10-K diff cannot see risks updated since.
- This play produces no statistics. The count of risk factors (42 against 44 in the AMD example) is not a sample, so the common.md §5 sample-size rule does not apply.

## Inputs

Required:
- Ticker or company name (you find the CIK).

Defaults (state them in the output):
- Filings: the latest 10-K and the one before it, original filings rather than 10-K/As unless the amendment restates Item 1A.
- Baseline EBITDA: TTM operating income + D&A from the latest 10-Q or 10-K (a Calculation, not company-defined EBITDA).
- Risks to size: the "new" items plus any modified item ("substantially modified" or "minor edit") whose added sentences describe a real new exposure; usually 2 to 5. Ask the user if they want others. For a new exposure you do not size, say why (usually: no disclosed scale).
- Assumptions: low / base / high for each sized risk, chosen by you with a written basis unless the user gives them. No weights unless the user supplies them.
- Output folder `./stock-playbook/`, language per SKILL.md.

## Data

Follow common.md §1. Specifically:

| Input | Where | Label |
| --- | --- | --- |
| Accession numbers and primary documents | `https://data.sec.gov/submissions/CIK##########.json` (generic User-Agent), `filings.recent` where form is 10-K | Reported |
| 10-K full text (HTML) | www.sec.gov Archives often refuses scripts. Try, in order: the company's IR site mirror of the filing (many IR sites serve the same `.htm`), a web-fetch tool, or the built-in browser's page text. A fetch tool that returns a summary is not enough: the extractor needs the full text | Reported |
| Operating income, D&A, revenue | `scripts/sec.py --cik <CIK> --summary`; when D&A shows as missing or stale (companies change tags), read the cash-flow lines from the filings and build TTM as FY + current YTD - prior YTD | Reported, then Calculation |
| Revenue bases for revenue-at-risk (segment, region, product) | The 10-K's segment and geographic notes, or MD&A | Reported |
| Exposure sizes (guarantees, purchase commitments, charges already taken) | Notes to the financial statements, the latest 10-Q, and the risk text itself | Reported |

Save the two filings, the submissions JSON, the companyfacts cache and every JSON the script reads or writes under `<output>/data/`. Record each file's sha256 (the extract output prints it).

In the commands below, `<skill>` is the stock-playbook skill folder and `<output>` the output folder (default `./stock-playbook/`). Amounts in the scenario input are in currency units (dollars), not millions.

## Steps

1. **Find the filings.** Read the submissions JSON; note both 10-K accession numbers, filing dates and period ends, and the latest 10-Q after the current 10-K. If a 10-K/A exists, open it (its Explanatory Note says what it changes) and record whether it touches Item 1A; list it in the sources either way.
2. **Save both 10-Ks** (and the latest 10-Q) as `.htm` under `<output>/data/`. HTML is better than text because headings are bold, which is how the extractor finds them.
3. **Extract** each one:
   ```
   python <skill>/scripts/risk_diff.py extract <output>/data/<prior>.htm --out <output>/data/prior_risks.json --out-md <output>/data/prior_risks.md
   python <skill>/scripts/risk_diff.py extract <output>/data/<current>.htm --out <output>/data/current_risks.json --out-md <output>/data/current_risks.md
   ```
   Check the heading lists against the filing's own "Risk Factors Summary" if it has one: same count, same headings. If the count is off, look at the warnings, try `--heading-style italic`, or save the section as `.txt` and mark headings with `## `, then rerun. One heading style is used per filing; a filing that mixes bold and italic risk headings needs the `## ` route.
4. **Diff:**
   ```
   python <skill>/scripts/risk_diff.py diff <output>/data/prior_risks.json <output>/data/current_risks.json --out <output>/data/diff.json --out-md <output>/data/diff.md
   ```
   Score = 0.35 × heading similarity + 0.65 × body similarity (difflib, word level). Matched one-to-one if score ≥ 0.50, or if the headings are ≥ 0.90 similar. Unchanged needs score ≥ 0.98 AND no added or removed sentence; minor edit is ≥ 0.90 (or ≥ 0.98 with a sentence-level change, marked "sentence-level change"); otherwise substantially modified. The script lists added and removed sentences for every matched risk, and for new and removed risks the share of their sentences found elsewhere in the other year. For a new risk with no prior risk scoring ≥ 0.30, the best prior match prints as "none >= 0.30": the exact score was not computed, so do not call it zero.
5. **Read the flagged risks.** For each new, removed and substantially modified item, read both versions. Also scan the added sentences of every minor edit for new facts (a dated event, a dollar amount, a named shortage, rule, customer or competitor): a small edit score does not mean an unimportant change. Decide, and say in the note:
   - truly new exposure, or reorganised / reworded (for example, two standalone risks folded into a broader one);
   - for modified ones, which added sentences carry new facts and which are boilerplate.
   Then give the counts after reading (new exposures, reorganisations, resolved, updates, rewording).
   
   5b. **Later 10-Q.** If a 10-Q was filed after the current 10-K, extract its Part II Item 1A the same way and diff it against the current 10-K (`diff current_risks.json q_risks.json`). List added risks and the added sentences that carry new facts in a separate section of the note.
6. **Baseline EBITDA.** Run `python <skill>/scripts/sec.py --cik <CIK> --summary --cache-dir <output>/data --out <output>/data/fundamentals.json`. If `ebitda.ttm` is present, use it. If D&A is missing or stale, build operating income and each D&A line from the filings as terms (FY, minus prior YTD, plus current YTD) in the scenario input. The script does the sum. Check the statements for non-cash items inside operating income that distort the proxy, such as contra-revenue customer warrants, and say which part sits inside operating income.
7. **Write the scenario input** (`<output>/data/scenario_input.json`, schema in the script docstring). For each sized risk choose one method:
   - `revenue_at_risk`: revenue base (a Reported segment, region or product line) × share at risk × contribution margin;
   - `direct_cost`: a dollar amount (a charge, a payment under a guarantee, a fine).
   Give low ≤ base ≤ high, a `horizon` (`annual_run_rate` for a loss that recurs each year, `one_off` for a charge that lands once), a `basis` sentence that names the sources the scale came from, and `chosen_by`. A deferral moves EBITDA between periods rather than removing it; say so in the basis. Use the company's own disclosed scale where there is one (a charge already taken, a maximum guarantee exposure). Never add probabilities. Add `weights` only if the user gives them.
8. **Run the scenarios:**
   ```
   python <skill>/scripts/risk_diff.py scenario <output>/data/scenario_input.json --out <output>/data/scenario.json --out-md <output>/data/scenario.md [--chart <output>/data/scenario.png]
   ```
   The table shows each risk's horizon, a subtotal per horizon when both appear, and the combined total.
9. **Write the note** with the template below, copying the script's tables verbatim. Then check per common.md §6.

## Pitfalls specific to this play

- **Table-of-contents hits.** "Item 1A" appears in the TOC and in cross-references. The extractor keeps the candidate with the longest span to Item 1B / 1C / 2. Confirm the start and end lines it reports.
- **Reorganisation looks like change.** Companies regroup risks. In AMD's FY2025 10-K the separate Intel and Nvidia "dominance" risks were dropped as headings and folded, reworded, into the competition risk. The diff shows two removals and a rewritten body; the substance stayed. The sentence-level hint misses reworded moves, so read them.
- **Heading kept, body rewritten.** Matched on heading only (flagged `matched_on_heading_only`). The added-sentence list is then most of the body; summarise what is actually new.
- **Dates inside the risk text** (a rule from April 2025, a charge in Q2) are disclosures of what already happened. Do not size a past charge as a new future impact; use it as a scale reference.
- **Revenue at risk is not EBITDA at risk.** Multiply by a contribution margin. Gross margin is a rough stand-in: amortization in cost of sales makes GAAP gross margin understate the EBITDA contribution, while variable opex works the other way; say which way each pushes.
- **Geographic revenue by billing location is not end-market exposure.** A country's billings include parts shipped to manufacturers there for products sold worldwide. If the exposed product line is narrower than the base, say so.
- **Minor edits can carry new facts.** A one-line addition (a shortage, a new figure) barely moves the score. Scan their added sentences too.
- **Later 10-Qs update risk factors.** Risk factors updated in a 10-Q (Part II, Item 1A) after the 10-K are not in a 10-K-to-10-K diff. Check the latest 10-Q's Item 1A (step 5b) and list what it adds.
- **One-off and run-rate impacts do not add up cleanly.** A one-off charge and a yearly revenue loss are different time bases. Label each with its horizon and read the per-horizon subtotals.
- **Some costs do not hit EBITDA.** Guarantee payments, fines or impairments may land below operating income or in non-GAAP adjustments. Say where the cost would likely be booked, and that the EBITDA proxy may not show it.
- **Stacked totals add up the worst case.** The total adds every risk at the same level. Many risks are linked (export controls and China demand), so the high total may double-count. Never present the total as expected.
- **Period mismatch.** Revenue bases often come from the 10-K fiscal year while the EBITDA baseline is TTM. Print both periods.
- **EBITDA proxy.** Operating income + D&A is not company-defined adjusted EBITDA. It includes stock compensation and any non-cash items in operating income. Check for contra-revenue non-cash items such as customer warrants (grant-date value reduces revenue, remeasurement usually goes to other income), and say how much sits inside operating income.

## Output template

`<output>/<YYYY-MM-DD>_<TICKER>_risk-diff.md` (Chinese) and/or `.en.md` (English).

### English

```markdown
# {TICKER} — 10-K risk factors, FY{CUR} vs FY{PRIOR}, with EBITDA scenarios

> Research and scenario analysis from public data. Not investment advice, not a recommendation to buy or sell, and not a price target. Backtests and scenarios are not forecasts.

**What was asked:** {one line}

## Result
{Two or three sentences: how many risks are new / removed / substantially modified after reading them, the one or two that matter most, and the base-case stacked EBITDA impact range.}

### Mechanical diff (script output)
| Status | Count |
(copy from diff.md)

### What changed, after reading
| Current / prior ID | Status (script) | Reading | What is new [S#] |
| --- | --- | --- | --- |
| ... | new / removed / substantially modified / minor edit | new exposure / reorganised / resolved / update / boilerplate | ... |
(label every figure inline, e.g. "$8.5bn (Reported) [S3]", "$45,436m (Calculation: FY + 9M − 9M) [S4]")

### Updates in the latest 10-Q (Part II, Item 1A)
{counts from the 10-K-to-10-Q diff, and the added facts that matter [S#]}

### EBITDA scenarios (Scenario; inputs are Assumptions)
Baseline: {value} ({period}), Calculation: operating income + D&A [S#].
| ID | Risk | Method | Horizon | Low $m | Base $m | High $m | Low % | Base % | High % |
(copy from scenario.md, including the subtotal and Total rows and the pro-forma line)

## Assumptions
| ID | Inputs | Chosen by | Basis [S#] |
(copy from scenario.md; add the defaults: filings used, thresholds, which risks were sized and why)

## What this does not tell you
- {run-specific limits: reorganised risks, costs below EBITDA, linked risks, period mismatch, proxy EBITDA, ...}

## Sources
| ID | Document | Period | URL | Retrieved |
| --- | --- | --- | --- | --- |

## Notice
Research and scenario analysis from public data. Not investment advice, not a recommendation to buy or sell, and not a price target. Backtests and scenarios are not forecasts.
```

### 中文

```markdown
# {TICKER}｜10-K 风险因素对比（FY{CUR} 对 FY{PRIOR}）及 EBITDA 情景

> 基于公开资料的研究与情景分析，不是投资建议，不是买卖推荐，也不是目标价。回测与情景都不是预测。

**问题：** {一句话}

## 结果
{两三句话：人工阅读后，新增／删除／实质修改各几条，最重要的一两条，以及基准情景下叠加的 EBITDA 影响区间。}

### 机械对比（脚本输出）
| 状态 | 数量 |
（从 diff.md 复制，状态名可附中文：new 新增、removed 删除、substantially modified 实质修改、minor edit 小幅修改、unchanged 未变）

### 阅读后的变化
| 本年／上年编号 | 脚本判定 | 阅读结论 | 新内容 [S#] |
| --- | --- | --- | --- |
| ... | ... | 新风险敞口／重组改写／已了结／更新／套话 | ... |
（每个数字都在行内标注类别，例如“85 亿美元（披露值）[S3]”“454.36 亿美元（计算：FY + 9M − 9M）[S4]”）

### 最新 10-Q 的更新（第二部分 Item 1A）
{10-K 对 10-Q 的对比计数，以及重要的新增事实 [S#]}

### EBITDA 情景（情景；输入为假设）
基准：{数值}（{期间}），计算：营业利润 + 折旧摊销 [S#]。
| 编号 | 风险 | 方法 | 期限 | 低 $m | 基准 $m | 高 $m | 低 % | 基准 % | 高 % |
（从 scenario.md 复制，含分期限小计、合计行与调整后 EBITDA；期限：annual_run_rate 每年重复，one_off 一次性）

## 假设
| 编号 | 输入 | 设定者 | 依据 [S#] |

## 本分析不能告诉你什么
- {针对本次运行的局限}

## 来源
| 编号 | 文件 | 期间 | 网址 | 获取日期 |
| --- | --- | --- | --- | --- |

## 说明
基于公开资料的研究与情景分析，不是投资建议，不是买卖推荐，也不是目标价。回测与情景都不是预测。
```

Use the same source ids in both languages and keep tables plain Markdown.
