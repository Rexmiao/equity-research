# NVIDIA (NVDA) Q3 FY2027 Earnings Analysis

> English version. The Chinese original is [`2027-Q3_earnings.md`](2027-Q3_earnings.md); figures, sources and labels are the same in both. If they ever differ, check the primary sources in Section 8.

- **Period**: NVIDIA's **third quarter of fiscal 2027** (Q3 FY27), 2026-07-27 to **2026-10-25** (13 weeks). NVIDIA's fiscal year ends around the last Sunday of January, so FY2027 roughly covers February 2026 to January 2027 in calendar terms; "Q3 FY27" is August–October 2026, **not** the third calendar quarter of 2027.
- **Released**: after the close on 2026-11-17 (8-K Exhibit 99.1 press release, CFO Commentary, earnings call). The company said it will file this quarter's 10-Q "in the coming weeks"; as of 2026-11-28 it was not yet on EDGAR. Next quarter, Q4 FY27, **includes an extra week (14 weeks)** [Disclosed].
- **Written**: 2026-11-28 (New York time) by Claude Code, using the framework of the `equity-research:earnings-analysis` skill, adapted under this project's rules to Markdown with no rating or price target. Pre-publication review on the same day: added the CFO Commentary, the call transcript and the 8-Ks of 2026-11-12 and 2026-11-23, and corrected the leadership section (**Jensen Huang was reinstated on 11-23**) among other items.
- These are personal research notes, **not investment advice**, and contain no buy or sell instructions.

**Labels**: [Disclosed] actual company figures (press release, CFO Commentary, 8-K); [Call] management's spoken remarks on the earnings call (paraphrased); [Guidance] management expectations; [Third-party] outside estimates or reports; [Estimate] my own calculation, with the method shown.

**Basis note**: starting in Q1 FY27, NVIDIA's non-GAAP measures **no longer exclude stock-based compensation**, and prior periods have been restated [Disclosed]; they cannot be compared directly with non-GAAP figures as originally reported for FY26 and earlier. The company uses two classifications: **reportable segments** (Compute & Networking, Graphics) and **market platforms** (Data Center: Hyperscale, AI Clouds/Industrial/Enterprise; Edge Computing) [Disclosed, CFO Commentary].

---

## 1. Summary

**Results beat the top of guidance.** Revenue of $115.84B rose 20% sequentially and 103% year over year, 7.3% above the midpoint of last quarter's guidance ($108.0B ± 2%) and above the top of the range (about $110.16B) [Estimate]. Non-GAAP gross margin of 74.9% beat the top of guidance (74.0% ± 50 bp), which management attributed to better product mix [Call]. Non-GAAP EPS was $2.68 and GAAP EPS $2.70 [Disclosed].

**Q4 guidance is $130.0B ± 3% for a 14-week quarter, with gross margin guided to 71%–72%.** That is +12% sequentially as reported, or about +4% on a 13-week basis [Estimate, see 4.1]. Management called Q4 the gross-margin bottom: previously accepted customer orders are being filled at the old prices while supply costs have risen sharply; FY28 gross margin is expected to return to 72%–73% [Call].

**Leadership: reversed within two weeks.** On 11-11 the board accepted Jensen Huang's resignation as president, CEO and director; CFO Colette Kress became interim CEO and Harvey Jones the first chair of the board [Disclosed, 8-K]. The earnings were released during this period. **On 11-23 the board unanimously reinstated Huang as president, CEO and director**; the company said that, after reporting that Huang had been the target of a foreign intelligence effort, a committee of independent directors began an investigation that will proceed to conclusion; the board also formed a National Security and Export Control Committee and will hire a Chief Compliance Officer [Disclosed, 8-K]. On the earnings call the board chair linked the resignation to "personal behavior inconsistent with the company's code of conduct" [Call], a different emphasis from the 11-23 announcement; both are recorded here side by side.

**The four most important new points:**

1. **Vera Rubin generated nearly $20B of revenue in its first shipping quarter**, which management called the fastest product ramp in the company's history [Call].
2. **Networking revenue exceeded $21B**; the FY2028 revenue growth outlook was raised from about 70% to about 75% [Call].
3. **Supply commitments rose from $279B to $390B, mainly multi-year memory procurement** [Disclosed, CFO Commentary] — the most direct signal for the memory industry.
4. **Guarantees and off-balance-sheet commitments grew**: maximum guarantee exposure of $118B, of which about $105B is credit support for SB Energy's Ohio campus (leased to OpenAI for 20 years); neocloud agreement commitments of $32B [Disclosed].

## 2. Versus guidance and consensus

| Metric | Q3 FY27 actual [Disclosed] | Prior guidance (2026-08-26) [Guidance] | Vs. guidance midpoint [Estimate] | Consensus [Third-party] | Vs. consensus [Estimate] |
| --- | --- | --- | --- | --- | --- |
| Revenue | $115.844B | $108.0B ± 2% | +$7.84B (+7.3%), above the top end | About $108.7B (range across sources $104.0–111.4B) | About +6.5% |
| Non-GAAP gross margin | 74.9% | 74.0% ± 50 bp | +90 bp, above the top end | — | — |
| GAAP gross margin | 74.8% | 74.0% ± 50 bp | +80 bp | — | — |
| Non-GAAP operating expenses | $8.841B | About $9.0B | About $0.16B lower (management cited mainly the timing of NRE expenses) [Call] | — | — |
| Non-GAAP EPS | $2.68 | Not given | — | About $2.47–2.50 | About +7%–8.5% |

**Consensus note**: this project has no LSEG / FactSet / Bloomberg access. Pre-release estimates found online differ: 24/7 Wall St. lists revenue of $108.73B and EPS of $2.47; Zacks cites an EPS consensus of $2.50; Benzinga $103.95B / $2.34; Chartmill $111.36B / $2.53 [all Third-party, unverified]. Because non-GAAP now includes stock-based compensation, some providers' EPS estimates may still use the old basis. The "about $108.7B" in the table is for scale only.

## 3. Results in detail

### 3.1 Revenue mix

**By market platform** [Disclosed, CFO Commentary]:

| Platform | Q3 FY27 ($B) | Q2 FY27 | Q3 FY26 | Q/Q | Y/Y |
| --- | --- | --- | --- | --- | --- |
| Data Center | 107.6 | 89.0 | 51.2 | +21% | +110% |
| └ Hyperscale | 60.1 | 48.7 | 35.1 | +23% | +71% |
| └ AI Clouds, Industrial & Enterprise | 47.5 | 40.3 | 16.1 | +18% | +195% |
| Edge Computing | 8.2 | 7.2 | 5.8 | +14% | +42% |
| **Total** | **115.8** | **96.2** | **57.0** | **+20%** | **+103%** |

**By reportable segment** [Disclosed]: Compute & Networking $106.0B (+108% y/y), Graphics $9.8B (+62% y/y).

**Other breakdowns**:

- Networking revenue exceeded $21B, with CPO scale-out switches in volume production [Call]. Compute was about $86.6B [Estimate: 107.6 − 21; networking taken at its floor, so this is an upper bound].
- The Vera Rubin platform generated nearly $20B of revenue in its first shipping quarter; production shipments began in August [Call].
- Frontier labs are expected to contribute about 15% of this year's Data Center revenue [Call].
- **China**: sales of licensed Hopper data-center products to China were $2.4B this quarter; Q4 guidance includes none, and the company said it is no longer shipping licensed Hopper data-center products to China [Disclosed / Call]. The US Commerce Department released new export controls that week, which the company is still assessing [Call].
- Edge Computing growth came from Blackwell workstations and edge compute for physical AI; higher memory and system prices continue to weigh on consumer PC demand [Disclosed].

### 3.2 Margins and expenses

| | Q3 FY27 | Q2 FY27 | Q3 FY26 |
| --- | --- | --- | --- |
| GAAP gross margin [Disclosed] | 74.8% | 75.0% | 73.4% |
| Non-GAAP gross margin [Disclosed] | 74.9% | 75.0% | 73.5% |
| GAAP operating expenses ($B) [Disclosed] | 9.156 | 8.408 | 5.839 |
| Non-GAAP operating expenses ($B) [Disclosed] | 8.841 | 8.232 | 5.800 |
| GAAP operating income ($B) [Disclosed] | 77.520 | 63.734 | 36.010 |
| GAAP operating margin [Estimate] | 66.9% | 66.3% | 63.2% |
| GAAP net income ($B) [Disclosed] | 65.287 | 59.688 | 31.910 |
| Non-GAAP net income ($B) [Disclosed] | 64.870 | 53.954 | 30.979 |
| GAAP diluted EPS ($) [Disclosed] | 2.70 | 2.46 | 1.30 |
| Non-GAAP diluted EPS ($) [Disclosed] | 2.68 | 2.22 | 1.27 |

Operating margin method: operating income ÷ revenue (Q2 revenue of $96.2B is a rounded figure, so the Q2 margin is approximate).

- **Gross margin**: the year-over-year increase came from a better Blackwell Ultra mix; the small sequential decline reflects the early Rubin ramp [Disclosed, CFO Commentary].
- **GAAP EPS above non-GAAP**: net gains on equity securities were $1.8B this quarter — $2.8B of gains on publicly held securities and a $1.0B net loss on non-marketable investments (including $1.8B of impairments) [Disclosed] — which non-GAAP excludes.
- **Tax**: GAAP effective tax rate 17.4%, non-GAAP 17.0% [Disclosed].
- **Operating expenses** rose 57% year over year, mainly compute infrastructure and employee compensation [Disclosed], still far slower than revenue.

### 3.3 Cash flow, balance sheet and commitments

| Item | Q3 FY27 [Disclosed] | Comparison |
| --- | --- | --- |
| Operating cash flow | $48.253B | Q2 $24.077B; the sequential increase was partly due to the timing of federal cash tax payments [Disclosed] |
| Capex (incl. intangibles) | $4.422B | — |
| Free cash flow (company definition) | $43.777B | Q2 $21.341B |
| Cash + marketable debt securities | $53.5B | $56.6B at end of Q2; $56.7B a year earlier |
| Marketable equity securities | $44.219B | — |
| Inventory | $39.7B | $31.6B at end of Q2 (built for the Rubin ramp) [Disclosed] |
| Accounts receivable | $81.0B, DSO 64 days | 60 days in Q2; due to shipment linearity after the Rubin launch and extended payment terms on large multi-quarter agreements with certain investment-grade customers [Disclosed] |
| Long-term debt | $32.371B | $7.469B at 2026-01-25; $1.0B of senior notes repaid this quarter [Disclosed] |

**Commitments and guarantees** [Disclosed, CFO Commentary, as of 2026-10-25]:

| Category | Amount ($B) | Notes |
| --- | --- | --- |
| Supply and capacity commitments | 390 | 279 last quarter; the increase is mainly multi-year memory procurement. Of which remainder of FY27 69, FY28 203, FY29 92 |
| Cloud service agreements + data-center leases not yet commenced | 102 | 74 last quarter; leases up to 20 years, commencing between Q4 FY27 and FY33 |
| Equity investment commitments | 20 | Frontier labs, infrastructure financiers and others, subject to contingencies |
| Neocloud agreements (additional commitments) | 32 | Effective only once the counterparty secures financing and the compute is deployed and accepted |
| Maximum guarantee exposure | 118 | Includes about 105 for SB Energy's Ohio campus (about 4.25 GW, leased to OpenAI for 20 years, first building expected to take effect in FY29); no payments made to date |

**Interpretation**: NVIDIA is using its own balance sheet to support customers' data-center buildout (credit support for land, power and shell, and revenue sharing with neoclouds). This expands demand but also leaves NVIDIA carrying part of its customers' credit risk. Whether the guarantees turn into actual payments depends on customers (such as OpenAI) continuing to pay 20-year leases — a risk dimension that is new this quarter and was not part of the thesis before (judgment).

### 3.4 Shareholder returns

This quarter NVIDIA repurchased $22.1B of shares and paid $6.0B of dividends, $28.1B in total (a record); in September the board added $150B to the buyback authorization, with about $227.3B remaining at quarter end, planned to be used by the end of FY28; quarterly dividend $0.25 [Disclosed]. Management said it will return all excess free cash flow, net of strategic uses, to shareholders going forward [Call].

## 4. Guidance

### 4.1 Q4 FY27 guidance [Guidance]

| Metric | Guidance |
| --- | --- |
| Revenue | $130.0B ± 3% (about $126.1–133.9B); no Data Center compute revenue from China assumed |
| GAAP / non-GAAP gross margin | 71.0%–72.0% |
| GAAP operating expenses | About $11.0B |
| Non-GAAP operating expenses | About $10.7B (affected by the extra week and transition-related costs) |
| FY27 tax rate | 16.0%–18.0% |
| Weeks | 14 (one extra week) |

**Week adjustment [Estimate]**: 130.0 × 13 ÷ 14 ≈ $120.7B, about +4.2% versus this quarter's $115.8B; as reported it is +12.2%. This is a mechanical adjustment; shipments in a new-platform ramp often cluster at quarter end and are not necessarily even by week. Also note that Q3's $2.4B of China Hopper revenue does not recur in Q4; excluding it, the Q3 base is about $113.4B [Estimate].

**Gross margin**: 71%–72% is consistent with the outlook given last quarter; management called Q4 the gross-margin bottom — supply costs rose sharply during the year, the company is filling already-accepted customer orders without passing costs through immediately, and new pricing applies from the new fiscal year; FY28 gross margin is expected at 72%–73% [Call]. Combined with the $390B of supply commitments, mostly memory, higher memory prices are one of the main sources of the margin decline (judgment; the company did not quantify individual cost items).

**Full-year estimate**: FY27 revenue for the first three quarters was 81.6 + 96.2 + 115.8 ≈ $293.6B; adding the Q4 guidance midpoint gives about $423.6B for the year [Estimate; Q1 and Q2 use rounded press-release figures].

### 4.2 FY2028 outlook

On the call, Kress raised the FY2028 revenue growth outlook from about 70% to about 75%, off a "higher FY27 base"; she also expects FY28 CPU revenue and enterprise revenue each to more than double, and physical AI revenue to exceed $25B this year [Call]. Using the FY27 estimate above, 75% growth implies FY28 revenue of about $740B [Estimate: 423.6 × 1.75] — this applies the company's growth rate to my estimated base and is **not an amount the company gave**.

## 5. Thesis update

This project had no NVDA thesis file before; this section is the first record and can later move to `coverage/NVDA/thesis.md`.

### 5.1 What this quarter strengthened

- **Demand still exceeds supply**: another step-up to $130B of Q4 guidance and a higher FY28 outlook; management says compute is "fully utilized" across the cloud providers and neoclouds it serves [Call].
- **Product cadence delivered**: Vera Rubin nearly $20B in its first quarter; Rubin Ultra (2027) and Feynman (2028) remain on track [Call].
- **Networking as a second growth engine**: more than $21B in a single quarter.
- **Cash generation**: $43.8B of free cash flow in one quarter.

### 5.2 New questions from this quarter

- **Leadership and governance**: the CEO resigned and was reinstated within 12 days; the independent committee's investigation is ongoing, and the company continues to cooperate with government investigations and inquiries [Disclosed]. Its findings, and whether they affect export licenses or customer relationships, cannot be judged yet.
- **Gross margin**: Q4 at 71%–72% is the bottom and FY28 is expected at 72%–73%, below this quarter's 74.9% — rising costs for memory and other components are compressing NVIDIA's margin level, the other side of memory makers' record margins.
- **A "heavier" balance sheet**: inventory, receivables (including extended terms), long-term debt, outside investments, supply commitments and guarantees all rose sharply at once.
- **Customer credit risk**: $118B of guarantees and $32B of neocloud commitments mean NVIDIA is partly carrying customers' financing risk.
- **China**: $2.4B of Hopper revenue in Q3, zero from Q4; new export controls still being assessed [Call].

### 5.3 Data points to track

| Data point | This quarter | Next check |
| --- | --- | --- |
| Revenue vs. guidance | $115.8B vs. $108.0B midpoint | Q4: $130.0B ± 3% (14 weeks) |
| Non-GAAP gross margin | 74.9% | Q4: 71%–72%; FY28: 72%–73% |
| Networking revenue | More than $21B | Q4 earnings call |
| Supply commitments | $390B (mostly memory) | 10-Q and Q4 |
| Inventory / receivables DSO | $39.7B / 64 days | 10-Q and Q4 |
| Guarantee exposure | $118B | Each quarter |
| Independent committee investigation | Ongoing | Company announcements |
| FY28 growth outlook | About 75% | Q4 earnings call |

## 6. Valuation and estimates

- **Estimates**: this project has no NVDA model yet, so there is no "old estimate → new estimate" comparison.
- **Valuation**: no live share price, so no multiples and no price target. A valuation comparison would be a separate note with dated prices and sources.

## 7. Link to the memory industry

NVIDIA is the largest buyer of HBM. Its supply commitments rose by about $111B this quarter, which the company explicitly attributes mainly to multi-year memory procurement [Disclosed]; Micron says the vast majority of its 2027 HBM is contracted at significantly higher prices year over year and is working with NVIDIA on a custom HBM4E; SK hynix says HBM4 becomes its main HBM product in Q4 [all company disclosures; see `sectors/memory/2026-11_memory_sector_overview.en.md`]. Memory makers' high margins are to a large extent NVIDIA's costs, and NVIDIA's lower gross-margin guidance is consistent with that.

## 8. Sources

All retrieved on 2026-11-28.

| Source | Period | Link | Used for |
| --- | --- | --- | --- |
| NVIDIA 8-K Exhibit 99.1 press release (2026-11-17), SEC EDGAR | Q3 FY27 (ended 2026-10-25) | https://www.sec.gov/Archives/edgar/data/0001045810/000104581026000088/q3fy27pr.htm | Income statement, cash flow, balance sheet, shareholder returns, Q4 guidance |
| NVIDIA CFO Commentary (2026-11-17) | Same | https://s201.q4cdn.com/141608511/files/doc_financials/2027/Q327/Q3FY27-CFO-Commentary.pdf | Market platform and segment breakdowns, China Hopper revenue, gross-margin drivers, commitments and guarantees, DSO, inventory |
| NVIDIA Q3 FY27 earnings call transcript (2026-11-17, provided on the company's investor relations site) | Same | https://s201.q4cdn.com/141608511/files/content_files/NVDA-3Q27-Earnings-Transcript.pdf | Networking revenue, Rubin revenue, FY28 outlook, gross-margin explanation, China, leadership remarks (paraphrased, no text reproduced) |
| NVIDIA 8-K (2026-11-12, Item 5.02) and attached press release | Leadership change | https://www.sec.gov/Archives/edgar/data/1045810/000104581026000082/nvda-20261111.htm ; https://www.sec.gov/Archives/edgar/data/1045810/000104581026000082/nvidiaannouncesceotransiti.htm | Huang's resignation, interim CEO, board chair |
| NVIDIA 8-K (2026-11-23, Item 5.02) attached press release | Leadership change | https://www.sec.gov/Archives/edgar/data/1045810/000104581026000090/nov23pressrelease.htm | Huang's reinstatement, continuing independent committee investigation, National Security and Export Control Committee |
| NVIDIA Q2 FY27 press release (2026-08-26) | Q2 FY27, incl. Q3 guidance | https://investor.nvidia.com/news/press-release-details/2026/NVIDIA-Announces-Financial-Results-for-Second-Quarter-Fiscal-2027/ | Prior Q3 guidance |
| NVIDIA Q3 FY27 10-Q | — | https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=0001045810&type=10-Q | Not filed as of 2026-11-28; to be checked once filed |
| 24/7 Wall St., Zacks, Benzinga, Chartmill | Pre-release consensus | https://247wallst.com/cards/nvidia-q3-2027-earnings-nvda-01m7nph36m2fmpwcfatxg16f2z ; https://www.zacks.com/stock/news/3031586/nvidia-q3-earnings-beat-on-data-center-demand-rubin-ramp-up | Third-party, inconsistent bases, unverified |

No press-release or earnings-call text was reproduced in full; management statements are paraphrased.

## 9. Bilingual summary

**English**: NVIDIA's Q3 FY2027 (Aug–Oct 2026) revenue of $115.8B rose 20% q/q and 103% y/y, above the top of its $108B guidance; Data Center was $107.6B, networking exceeded $21B, and Vera Rubin generated nearly $20B in its first quarter. Q4 guidance is $130B ± 3%, but that quarter has an extra week, so 13-week-adjusted growth is about 4% q/q; gross margin is guided to 71–72%, which management called the bottom amid higher supply costs. Supply commitments rose to $390B, mainly multi-year memory procurement, and guarantees total $118B. Jensen Huang resigned on Nov 11 and was reinstated on Nov 23, while an independent board committee investigation continues. Personal research notes, not investment advice.

**中文**：英伟达 FY2027 Q3（2026 年 8–10 月）营收 1,158 亿美元，环比 +20%、同比 +103%，高于 1,080 亿美元指引上限；数据中心 1,076 亿美元，其中网络超过 210 亿美元，Vera Rubin 首季接近 200 亿美元。Q4 指引 1,300 亿美元 ± 3%，但该季多一周，按 13 周折算环比约 +4%；毛利率指引 71%–72%，管理层称存储等供应成本上升、Q4 为低点。供应承诺增至 3,900 亿美元，主要是多年期存储采购；担保敞口 1,180 亿美元。黄仁勋 11 月 11 日辞任、23 日复职，独立委员会调查仍在进行。本文为个人研究笔记，不构成投资建议。
