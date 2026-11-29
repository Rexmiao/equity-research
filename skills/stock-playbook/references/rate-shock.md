# Play 7 — rate-shock: higher rates versus a company's interest bill and free cash flow

Read `references/common.md` first. This file adds what is specific to this play.

The question is mechanical: if the reference rate is X bp higher for one to three years, how much more interest does the company pay, how much more does its cash earn, and what is left of free cash flow? The answer lives in the debt footnote, not in a sector rule of thumb, so model each tranche: fixed versus floating, spread, floor, hedges, maturity. Small caps matter most here because they borrow more through floating-rate term loans and their hedges are short.

## When to use

- "How do higher rates hit <company>?", "rate sensitivity of these small caps", "what if SOFR is 200 bp higher", "who has a maturity wall", "加息影响", "利率冲击".
- A list of companies to compare on the same shocks (batch mode).
- Not for: bank or insurer net interest margin, the valuation effect of a higher discount rate (that is `dcf`), or forecasting where rates will go.

## Inputs

Required:
- One or more companies (ticker or name).

Defaults (state them in the output; the user can change any):
- Shocks +100 / +200 / +300 bp, parallel, applied from day one and held for the horizon. Why parallel and instant: it is the conservative, transparent case; a gradual path sits between the base and the shock.
- Horizon 3 years (1–3 allowed), split into years from the balance-sheet date.
- Higher-for-longer (HFL) cases on: debt maturing inside the horizon refinances at a new rate. Fixed debt: its current market yield + shock, or a supplied absolute refinancing rate (used as given in every HFL case; the script warns that the shock is not added). Floating debt: reference + shock + a refinancing spread (default: its current spread) + `refi_csa` (default 0, because new SOFR loans usually carry no CSA); an absolute `refi_rate` for floating debt is read as the rate at today's reference, and the shock is added to it.
- Cash yield moves one-for-one with the shock (`cash_beta` 1.0); EBITDA held at TTM; no tax shield (`tax_rate` 0). Why no tax shield by default: many small caps have losses or NOLs, so the pre-tax change is the cash change. Set the real rate if the company is a cash taxpayer.
- Reconciliation tolerance 15%.

## Data

Per common.md §1 (sources) and §2 (labels). Units: keep one unit per company (usually USD millions).

| Input | Where | Label |
| --- | --- | --- |
| Tranches: principal, fixed/floating, coupon or spread, CSA, floor, maturity | Latest 10-K or 10-Q debt footnote; 8-Ks for amendments, refinancings and repricings after the period end | Reported |
| Hedges: caps, swaps (notional, strike or fixed rate, start, end) | Derivatives footnote; Item 7A market-risk section | Reported |
| Scheduled repayments, mandatory prepayments | Debt footnote, credit agreement 8-K | Reported |
| Revolver capacity, drawn, commitment fee | Debt footnote, liquidity section of MD&A | Reported |
| Reference rate (SOFR) on the balance-sheet date | NY Fed API `https://markets.newyorkfed.org/api/rates/secured/sofr/search.json?startDate=...&endDate=...` (overnight SOFR; term SOFR is licensed, so label the proxy) | Market data |
| Cash, TTM interest expense, TTM interest income (`ttm_interest_income`), EBITDA, FCF | `scripts/sec.py --cik <CIK> --summary` and the filings (interest income is often tagged `InvestmentIncomeInterest`; read it from companyfacts if the summary lacks it); company Adjusted EBITDA / FCF from the earnings release, TTM = FY + YTD − prior YTD | Reported / Calculation |
| Cash yield | Last quarter's interest income × 4 / average of opening and closing cash for that quarter | Calculation |
| Non-cash interest (deferred financing amortisation, discount accretion, cap premium) | Interest-cost note | Reported / Calculation |
| Market yield of fixed notes, refinancing spread | Recent comparable deal by the same issuer (8-K), TRACE/FINRA quote, or the user | Market data / Assumption |

The company's own Item 7A sentence ("a one percentage point change would change annual interest expense by about $X") is the best cross-check. Compare it with year-1 interest expense in the +100 bp case minus the base case. Do not use "of which shock" for this, because that figure is net of the extra interest earned on cash.

## Steps

1. **Find the filings.** Latest 10-Q or 10-K, plus every 8-K after the period end with Item 1.01 or 2.03 (new debt, amendments). A refinancing after the quarter end changes the answer; model it as a second "pro forma" company in the same input file.
2. **Read the debt footnote yourself.** Fetch the full text (common.md §1); a summary is not enough because spreads, floors and CSAs are in the prose. Note every tranche, hedge, repayment and the revolver.
3. **Pull TTM figures** with `sec.py` and the earnings releases. Save everything under `<output>/data/`.
4. **Write the input JSON** (schema in the script docstring: `python scripts/rate_shock.py -h`). Put a `sources` note on every company-level number and a `source` on every tranche, saying Reported, Calculation (with the formula) or Assumption.
5. **Run:**

   ```
   python scripts/rate_shock.py <output>/data/rate_shock_inputs.json --shocks-bp 100,200,300 --horizon-years 3 --out <output>/data/rate_shock_result.json --out-md <output>/data/rate_shock_result.md
   ```

   Options: `--refi-rate 0.095` (one refinancing rate for all maturing debt in HFL: absolute for fixed debt, the rate at today's reference for floating debt), `--cash-beta 0.7`, `--tax-rate 0.21`, `--no-hfl`, `--reconcile-tolerance 0.10`, `--chart <png>` (only if matplotlib is installed).
6. **Read the reconciliation first.** If the modelled run-rate interest is off reported TTM interest by more than 15%, find out why before using the scenarios: a missed tranche, wrong spread, fees, capitalised interest, a debt change during the TTM period, or rates that moved during the year. A gap that you can explain (for example a refinancing after the period) may stay; say so in the output, and quote "FCF after (vs TTM interest)" for that company. If the "reported" TTM interest is itself built from the same disclosed terms as the model (for example 4 × one quarter's unused fee), set `"reconcile": false`: the check is not informative.
7. **Cross-check** the +100 bp year-1 shock effect with the company's Item 7A sensitivity.
8. **Write the output** with the template below; copy the script's tables verbatim.

## How to read the outputs

- **Run-rate today:** annualised interest at the balance-sheet date, no shock. All "Δ vs run-rate" figures start here.
- **Δ net interest vs run-rate** includes scheduled changes (a cap expiring, repayments, and in HFL rows the refinancing). **Of which shock** is the scenario minus its own zero-shock case in the same year (the base case for parallel rows, HFL +0bp for HFL rows): the rate effect alone. **Vs parallel base** is the scenario minus the base case; for HFL rows it adds the refinancing effect.
- **FCF after** = TTM FCF − Δ net interest vs run-rate × (1 − tax). It assumes the TTM FCF was earned at the run-rate interest bill. **FCF after (vs TTM interest)** (needs `ttm_interest_income`) instead subtracts the change in cash net interest from the level inside TTM FCF; use it whenever the run-rate does not reconcile, for example after a post-period refinancing. When TTM FCF is small, the percentage change is large; quote the amount as well.
- **EBITDA / cash interest** leaves out non-cash `other_interest_expense` (when `other_interest_noncash` is true). Coverage is n/a when EBITDA ≤ 0.
- **Net debt / EBITDA** = (debt today − cash today + cumulative extra after-tax interest) / EBITDA. Repayments do not change net debt in either funding mode (from cash, debt and cash fall together; "external" means funded outside the model), and base FCF is not assumed to pay down debt.
- **Interest income** is earned on cash less the extra after-tax interest paid in earlier horizon years, so in a large shock a company with little cash can earn less than in the base case by year 3; the driver line for cash income can then be positive.
- **Runway** (`years_of_liquidity_if_fcf_negative`) = year-end liquidity / −FCF after; year-end liquidity does not deduct earlier years' negative base FCF, so it flatters a company that already burns cash.
- **Drivers** split the final-year change by tranche, with the cash-income offset as its own line.

## Pitfalls specific to this play

- **Floors.** A 0.75% or 1.00% SOFR floor matters only when SOFR is near it; with SOFR around 4% the floor is not binding and the shock passes through in full. The script applies `max(reference + shock, floor)`.
- **Caps are not swaps.** A cap protects only above its strike, and only until it ends. Most small-cap caps end within one to two years, so the "base" case already rises when the cap rolls off. Check which rate the strike is compared with (Gogo's cap compares SOFR + 0.26% CSA with the strike: `strike_basis: "index"`).
- **CSA.** Older SOFR loans add a credit spread adjustment (about 0.11% / 0.26% / 0.43% for 1 / 3 / 6 months). The tenor the borrower chose is rarely disclosed; state the one you assumed.
- **Post-period refinancing.** An amend-and-extend after the quarter end can raise the margin by 200 bp. Model the new terms as a pro forma company; expect the reconciliation against old TTM interest to fail, and explain it.
- **GAAP versus cash interest.** Reported interest expense includes non-cash items (deferred financing amortisation, discount accretion, cap premium amortisation) and is net of capitalised interest and cap receipts. Put non-cash items in `other_interest_expense`; they cancel out of the deltas but matter for coverage and reconciliation.
- **Cap receipts and one-offs in FCF.** Some companies (Gogo) add interest-rate-cap proceeds and temporary reimbursements (for example FCC Rip-and-Replace proceeds) to their own FCF definition. Say which FCF definition you used, and show FCF with and without the one-offs (a second company entry with a different `ttm_fcf` is the simplest way).
- **Refinancing assumptions per tranche.** A company-level `refi_spread` applies to every maturing floating tranche; set a tranche-level `refi_spread` where a loan's own margin differs, or the HFL case may quietly cut or raise its margin.
- **Swaps and floors.** A pay-fixed swap is modelled as unfloored: if the loan floor binds (large negative shocks), the borrower pays the floor gap on top of the swap rate.
- **Adjusted versus GAAP EBITDA.** Coverage on company-defined Adjusted EBITDA looks better than on operating income + D&A. Label which one, never mix them across companies in one table without saying so.
- **Cash yield.** Interest income / ending cash overstates the yield if cash fell during the quarter; use the average of the quarter's opening and closing balances (both are in companyfacts). Cash held abroad or in operating accounts may not earn the money-market rate; lower `cash_beta` if so.
- **Net-cash companies.** Higher rates raise their interest income, so FCF rises in every shock. Interest coverage is meaningless (the script prints ">100x" or "n/a"); talk about the cash-income gain and the undrawn revolver instead.
- **Second-order effects are out of scope.** Demand, wages, input costs, covenant tests, ratings and refinancing availability all move with rates; the script holds EBITDA flat. Say this every time.

## Output template — English

```markdown
# {NAME(S)} — rate shock on interest and free cash flow, {HORIZON}-year horizon from {AS_OF}

**What was asked:** {one line}.

**Result.** {Two or three sentences: the +X bp and HFL final-year change in net interest and FCF for each company, the tranche that drives it, and whether the base model reconciled with reported interest.}

## Debt today
| Tranche | Type | Principal | Rate terms | Maturity | Hedge | Source |
| --- | --- | --- | --- | --- | --- | --- |

## Reconciliation
(script table) + one line on any gap above 15% and its cause; the company's own Item 7A sensitivity versus the model's +100 bp year-1 shock effect.

## Maturity wall
(script tables)

## Scenarios (final horizon year)
(script summary table, captioned with the EBITDA and FCF definition used for each company; add year-by-year rows if the path matters)

## What drives the change
(script drivers table for the largest shock, parallel and HFL)

## Net-cash comparison
{If a net-cash company was run: how its result differs and why.}

## Assumptions
| Assumption | Value | Set by |
| --- | --- | --- |
| Shocks, instant and parallel | ... bp | user / Claude |
| Horizon | ... years | |
| Refinancing rate or spread (HFL) | ... | |
| Cash yield and pass-through | ... | |
| Tax rate on the change | ... | |
| EBITDA held at TTM | ... | |
| Repayment funding | cash / external | |
| Other (CSA tenor, cap allocation, pro forma cash) | ... | |

## What this does not tell you
{Specific to this run: business effects of higher rates, covenants, refinancing access, items you could not verify, proxies used.}

## Sources
| Id | Document | Period | URL | Retrieved |
| --- | --- | --- | --- | --- |

## Notice
Research and scenario analysis from public data. Not investment advice, not a recommendation to buy or sell, and not a price target. Backtests and scenarios are not forecasts.
```

## Output template — 中文

```markdown
# {名称}｜利率冲击对利息与自由现金流的影响（{AS_OF} 起 {HORIZON} 年）

**问题：** {一句话}。

**结果。** {两三句：各公司在 +X bp 与“高利率更久”情景下最后一年的净利息与 FCF 变化、主要来自哪一笔债务，以及基准模型与报告利息是否对得上。}

## 当前债务
| 债务 | 类型 | 本金 | 利率条款 | 到期日 | 对冲 | 来源 |
| --- | --- | --- | --- | --- | --- | --- |

## 对账
（脚本表格）＋一句话说明超过 15% 的差异及原因；公司 7A 项自披露的敏感度与模型 +100 bp 第一年冲击效应的对照。

## 到期墙
（脚本表格）

## 情景（期末年度）
（脚本汇总表，并注明每家公司所用的 EBITDA 与 FCF 口径；如路径重要，加上逐年数据）

## 变化来自哪里
（最大冲击下平行与“高利率更久”两种情景的驱动表）

## 净现金公司对照
{如运行了净现金公司：结果有何不同、为什么。}

## 假设
| 假设 | 数值 | 由谁设定 |
| --- | --- | --- |
| 冲击幅度（即时、平行） | ... bp | 用户 / Claude |
| 期限 | ... 年 | |
| 再融资利率或利差（高利率更久） | ... | |
| 现金收益率与传导系数 | ... | |
| 变化部分的税率 | ... | |
| EBITDA 维持 TTM 水平 | ... | |
| 还款资金来源 | 现金 / 外部 | |
| 其他（CSA 期限、利率上限分配、备考现金） | ... | |

## 这份分析不能告诉你什么
{针对本次运行：加息对业务本身的影响、契约条款、再融资可得性、未能核实的项目、使用的代理变量。}

## 来源
| 编号 | 文件 | 期间 | 链接 | 获取日期 |
| --- | --- | --- | --- | --- |

## 说明
基于公开资料的研究与情景分析，不是投资建议，不是买卖推荐，也不是目标价。回测与情景都不是预测。
```
