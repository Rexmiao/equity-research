# Micron (MU) FQ4 FY2026 Earnings Analysis

> English version. The Chinese original is [`2026-Q4_earnings.md`](2026-Q4_earnings.md); figures, sources and labels are the same in both. If they ever differ, check the primary sources in Section 7.

- **Period**: Micron's fiscal fourth quarter of 2026 (FQ4 FY26), 2026-05-29 to **2026-09-03**. Micron's fiscal year is the 52- or 53-week period ending on the Thursday closest to August 31; **FY26 had 53 weeks** and FY25 had 52 [Disclosed, 10-K]. The extra week fell in FQ4, so this quarter had **14 weeks** (98 days) [Estimate: the 10-K's 53 weeks plus the period end dates 2026-05-28 → 2026-09-03]; the prior quarter and the year-ago quarter had 13 weeks.
- **Released**: after the close on 2026-09-30 (press release + prepared remarks). The next report (FQ1 FY27, ending around early December 2026) is expected in mid-to-late December; the date is to be confirmed by the company.
- **Written**: 2026-11-28 (New York time) by Claude Code, using the framework of the `equity-research:earnings-analysis` skill, adapted under this project's rules to Markdown with no rating or price target. Pre-publication review on 2026-11-28: added the FY26 10-K, verified the week count and segment basis, and corrected the RPO definitions and deposit terms.
- These are personal research notes, **not investment advice**, and contain no buy or sell instructions.

**Labels**: [Disclosed] actual company figures; [Guidance] management expectations; [Third-party] outside estimates or reports; [Estimate] my own calculation, with the method shown. Unless noted otherwise, margins and EPS are **non-GAAP** (the default basis of management's remarks); GAAP figures are marked separately.

---

## 1. Summary

**Results beat the top of guidance and consensus across the board.** Revenue of $54.23B was 8.5% above the midpoint of last quarter's guidance ($50.0B) and 6.2% above the LSEG consensus ($51.07B); non-GAAP EPS of $33.42 beat the $31.00 guidance midpoint and the $31.61 consensus. Gross margin of 87.0% was about 1 percentage point above guidance (about 86%).

**Next-quarter guidance stepped up sharply again.** FQ1 FY27 revenue guidance is $61.5B ± $1.5B, with the midpoint about 7.9% above the LSEG consensus ($57.02B); non-GAAP gross margin about 86.25%, EPS $38.15 ± $1.00. Management says FQ1 is the low point for FY27 gross margin and that revenue grows sequentially in every quarter of FY27.

**The three most important new points this quarter:**

1. **Long-term agreements (SCAs) expanded**: 26 signed, expected to be more than 35% of Micron's revenue through 2030; customer financial commitments of $32B, mostly cash deposits, with $12.3B of deposits received this quarter [Disclosed]. RPO has two figures: about **$134B** as of 2026-09-03 in the 10-K, with about one-quarter expected to be recognized in the next 12 months; and about $150B "to date" per the earnings call (2026-09-30), including agreements signed after quarter end [both Disclosed].
2. **Most of 2027 HBM is contracted at significantly higher prices**, and the gross-margin gap between HBM and conventional DRAM is narrowing; Micron is working with NVIDIA on the first custom HBM4E (NVHBM) [Disclosed].
3. **FY27 capex is going up**: about $11.5B in FQ1, about $25B in the first half and higher in the second half, with the increase mainly for cleanroom construction, largely for capacity from the second half of 2028 onward [Guidance].

**What to discount**: this quarter had an extra week (14 weeks), which inflates sequential growth; on a per-week basis sequential revenue growth was about 21%, not the reported 31% [Estimate, see 3.1].

## 2. Versus guidance and consensus

| Metric | FQ4 actual [Disclosed] | Prior guidance (2026-06-24) [Guidance] | Vs. guidance midpoint | LSEG consensus [Third-party] | Vs. consensus |
| --- | --- | --- | --- | --- | --- |
| Revenue | $54.229B | $50.0B ± $1.0B | +$4.23B (+8.5%), above the top end | $51.07B | +$3.16B (+6.2%) |
| Non-GAAP gross margin | 87.0% | About 86% | About +100 bp | Not obtained | — |
| Non-GAAP EPS | $33.42 | $31.00 ± $1.00 | +$2.42 (+7.8%), above the top end | $31.61 | +$1.81 (+5.7%) |
| GAAP EPS | $32.87 | $30.73 ± $1.00 | +$2.14 (+7.0%) | — | — |

Differences are [Estimate]. Consensus is the LSEG figure cited by CNBC / Korea JoongAng Daily; other providers' revenue estimates ranged from $50.75B (Benzinga Pro) to about $50.95B (Visible Alpha) [Third-party]. This project has no Bloomberg / FactSet access and cannot verify consensus independently.

**Why it beat** (prepared remarks [Disclosed]): DRAM prices rose by a high-teens percentage sequentially and NAND prices by about 30%; NAND bit shipments rose about 10%. The gross-margin increase was "driven primarily by higher pricing and strong execution, partially offset by mix" (a higher HBM share pulls down CMBU gross margin; see 3.3).

## 3. Results in detail

### 3.1 Revenue and the week adjustment

| | FQ4 FY26 | FQ3 FY26 | FQ4 FY25 |
| --- | --- | --- | --- |
| Revenue ($B) [Disclosed] | 54.229 | 41.456 | 11.315 |
| Sequential / year over year [Disclosed] | +31% q/q | — | +379% y/y |
| Weeks | 14 [Estimate] | 13 | 13 [Estimate] |
| Revenue on a 13-week basis ($B) [Estimate] | 50.36 | 41.456 | 11.315 |
| Adjusted sequential growth [Estimate] | About +21% | — | — |

Method: 54.229 × 13 ÷ 14 = 50.36. This is a mechanical adjustment that assumes even weekly revenue; actual shipments and pricing are not necessarily evenly spread.

**Full year**: FY26 revenue was $133.19B versus $37.38B in FY25, up 256%; management said FY26 DRAM revenue exceeded $100B and data-center revenue roughly quadrupled [Disclosed].

### 3.2 By technology: DRAM and NAND

| | FQ4 revenue [Disclosed] | Share [Disclosed] | Q/Q [Disclosed] | Y/Y [Disclosed] | Bit shipments (q/q) [Disclosed] | Price (q/q) [Disclosed] |
| --- | --- | --- | --- | --- | --- | --- |
| DRAM | $39.8B | 73% | +27% | +343% | Up mid-single digits | Up high-teens % |
| NAND | $14.1B | 26% | +42% | +526% | About +10% | About +30% |

Implied prior-quarter size: DRAM about $31.3B (39.8 ÷ 1.27), NAND about $9.9B (14.1 ÷ 1.42) [Estimate].

**NAND is worth noting**: NAND grew faster sequentially (+42%) than DRAM (+27%) this quarter, and its price increase (about 30%) was also larger. Data-center SSD revenue was nearly $10B, more than 10 times the year-ago quarter and more than two-thirds of NAND revenue [Disclosed]. This matches the strong data-center SSD trend at Sandisk and Kioxia (see `sectors/memory/2026-11_memory_sector_overview.en.md`).

### 3.3 By business unit

| Business unit | Revenue ($B) [Disclosed] | Share [Disclosed] | Q/Q [Disclosed] | Gross margin [Disclosed] | GM change q/q [Disclosed] | Operating margin [Disclosed] |
| --- | --- | --- | --- | --- | --- | --- |
| Cloud Memory CMBU (incl. HBM) | 16.283 | 30% | +18% | 83% | Flat | 76% |
| Core Data Center CDBU | 18.002 | 33% | +56% | 90% | +290 bp | 85% |
| Mobile and Client MCBU | 13.114 | 24% | +14% | 90% | +260 bp | 88% |
| Automotive and Embedded AEBU | 6.824 | 13% | +47% | 84% | +470 bp | 79% |

- The four units sum to $54.223B, $6M short of total revenue of $54.229B. The 10-K shows the difference is **All Other**, which is not a reportable segment ($24M for all of FY26) [Disclosed].
- **Segment basis** (10-K): segment profit excludes "unallocated" items, which are mainly stock-based compensation, plus a $500M patent license charge in FY26 [Disclosed]. Segment gross and operating margins are therefore close to a non-GAAP basis and should not be compared directly with consolidated GAAP margins. FY26 segment revenue: CMBU $43.09B, CDBU $37.59B, MCBU $36.60B, AEBU $15.89B [Disclosed].
- **Customer concentration**: no single customer was 10% or more of total revenue in FY26; one customer was 17% in FY25 (mainly in CMBU) [Disclosed, 10-K].
- **CMBU gross margin was flat**: management attributed this to "higher pricing, offset by higher HBM mix" [Disclosed]. That implies **HBM gross margin is still below conventional DRAM** — the background to management's point that 2027 HBM price increases "narrow the gross margin gap with conventional DRAM".
- **CDBU was the largest unit this quarter**, up 56% sequentially and about 11 times year over year (18.002 ÷ 1.577) [Estimate], driven by high-capacity server DRAM and data-center SSDs.
- **MCBU**: revenue growth came from pricing, with lower bit shipments [Disclosed]; nearly half of revenue came from 1γ products [Disclosed].

### 3.4 Margins and expenses

| | FQ4 FY26 | FQ3 FY26 | FQ4 FY25 |
| --- | --- | --- | --- |
| Non-GAAP gross margin [Disclosed] | 87.0% | 84.9% | 45.7% |
| GAAP gross margin [Disclosed] | 86.8% | 84.6% | 44.7% |
| Non-GAAP operating expenses ($B) [Disclosed] | 2.568 | 1.518 | 1.214 |
| Non-GAAP operating margin [Disclosed] | 82.3% | 81.2% | 35.0% |
| GAAP operating margin [Disclosed] | 80.7% | 80.4% | 32.3% |
| Non-GAAP net income ($B) [Disclosed] | 38.398 | 28.857 | 3.469 |
| GAAP net income ($B) [Disclosed] | 37.701 | 28.243 | 3.201 |

- **Operating expenses rose about $1.1B sequentially**: mainly higher FY26 incentive pay for all employees, plus a $300M community investment [Disclosed]. GAAP operating expenses also include a $500M patent license charge (excluded from non-GAAP) [Disclosed].
- **Tax**: $6.8B of tax this quarter, an effective rate of 15% [Disclosed]; FY27 guidance about 15.5% [Guidance].

### 3.5 Cash flow, balance sheet and shareholder returns

- Operating cash flow $43.97B; net capex $10.77B; adjusted free cash flow $33.20B [Disclosed]. FY26 adjusted free cash flow $62.31B [Disclosed].
- **Customer deposits are not in free cash flow**: SCA deposits are recorded in financing activities — $12.3B received this quarter, $12.75B for FY26; the deposits are unrestricted. The 10-K states that deposits are returned if the customer meets its minimum purchase commitments; otherwise Micron **may retain all or part of the deposit and recognize it as revenue**; nearly all deposits are scheduled to be repaid in 2029–2031 [Disclosed]. Noncurrent customer contract liabilities on the balance sheet rose from $568M to $12.90B [Disclosed].
- Inventory $10.4B, 129 days of inventory, up 9 days sequentially; management attributed this to build-ahead before node end-of-life and manufacturing incentive pay absorbed into inventory, and expects days of inventory to fall in coming quarters [Disclosed].
- Cash and investments $73.48B, debt $5.2B, net cash $68.3B; about $0.5B of debt reduced this quarter; rated BBB+ or equivalent by all three major agencies [Disclosed].
- Quarterly dividend $0.15 [Disclosed]. FY26 buybacks $650M [Disclosed]. Management says capital returns will increase after 2026-12-09 (the second anniversary of the CHIPS agreement signing), with a long-term goal of returning 100% of excess cash to shareholders [Guidance].

## 4. Guidance and management outlook

### 4.1 FQ1 FY27 guidance

| Metric | GAAP [Guidance] | Non-GAAP [Guidance] |
| --- | --- | --- |
| Revenue | $61.5B ± $1.5B | $61.5B ± $1.5B |
| Gross margin | About 85.95% | About 86.25% |
| Operating expenses | About $2.31B | About $2.06B |
| Diluted EPS | $37.84 ± $1.00 | $38.15 ± $1.00 |
| Diluted shares | About 1.15B | About 1.15B |
| Tax rate | About 15.5% | About 15.5% |

**Implied figures [Estimate]**:

- Non-GAAP operating income ≈ 61.5 × 86.25% − 2.06 ≈ $50.98B, an operating margin of about 82.9%.
- Non-GAAP net income ≈ 38.15 × 1.15 ≈ $43.87B.
- The revenue midpoint is +13.4% versus reported FQ4; versus FQ4 on a 13-week basis ($50.36B) it is about +22%. FQ1 is a 13-week quarter [Estimate].

### 4.2 FY27 as a whole (qualitative)

- Revenue grows sequentially every quarter; FQ1 is the gross-margin low, with higher margins after that but "a more moderate rate of price increases" [Guidance].
- FY27 operating expenses rise about $2.5B, mainly R&D and incentive pay [Guidance].
- Capex: about $11.5B in FQ1, about $25B in the first half, higher in the second half; construction capex grows much faster than equipment capex [Guidance]. FY26 net capex was $27.37B [Disclosed], so FY27 capex is very likely well above $50B [Estimate: $25B × 2 is the floor, and the second half is "higher"].

### 4.3 Industry outlook (management)

- Supply and demand in 2027–2028 will be "much tighter" than in 2026; no line of sight to when they return to balance [Guidance].
- Industry DRAM bits: mid-20s % in 2026, low-20s % in 2027–2028; NAND: low-20s % in 2026, mid-20s % in 2027–2028; HBM bit growth exceeds conventional DRAM through 2028 [Guidance].
- Server units grow in the high teens in both 2026 and 2027; PC and phone units may fall by double digits, though industry revenue still grows [Guidance].

### 4.4 Capacity and technology nodes

1γ DRAM and G9 NAND are the largest production nodes; next-generation DRAM and NAND nodes are expected in volume production in the second half of 2027 [Disclosed]. New-fab timetable: Singapore HBM packaging early 2027, Idaho ID1 mid-2027, Tongluo (Taiwan) mid-2027, Japan expansion late 2028, Singapore NAND fab second half of 2028, Idaho ID2 late 2028, first New York fab 2030 [Disclosed].

Leadership: Manish Bhatia was appointed president and chief operating officer, and Scott DeBoer president and chief technology and products officer [Disclosed].

## 5. Thesis update

This project had no MU thesis file before; this section is the first record and can later move to `coverage/MU/thesis.md`.

### 5.1 What this quarter strengthened

- **Better earnings visibility**: the SCA RPO (about $134B at quarter end in the 10-K; about $150B as of September 30 per the call) counts only agreements with a pricing framework, at minimum prices and committed volumes, which management calls "conservative" [Disclosed]. This is the first time Micron has had contracted revenue on this scale.
- **NAND is no longer a drag**: data-center SSDs pushed NAND growth and pricing above DRAM this quarter.
- **Balance sheet**: $68.3B of net cash, enough to fund the expansion internally.

### 5.2 New questions from this quarter

- **Capex raised near the top of the cycle**: FY27 capex rises significantly, mainly for cleanrooms that start up after 2028. If demand slows in 2028, this capacity will stack on top of peers' expansions (see Section 4.3 of the sector overview).
- **HBM margins still trail conventional DRAM**: a rising HBM share dilutes CMBU gross margin, so Micron's profit leverage comes more from conventional DRAM and NAND pricing — exactly the most cyclical parts.
- **One-off factors**: FQ4 had an extra week; incentive pay absorbed into inventory will weigh on FQ1 gross margin [Guidance]. Strip these out when comparing quarterly growth.
- **Two-way constraints from deposits and contracts**: Micron may keep deposits when customers miss their minimum purchases [Disclosed, 10-K], which protects Micron; but the 10-K risk factors also warn that these arrangements tie up available supply, limit Micron's flexibility as markets change, and could expose it to contractual damages if it fails to perform [Disclosed].

### 5.3 Data points to track

| Data point | This quarter | Next check |
| --- | --- | --- |
| Revenue vs. guidance | $54.23B vs. $50.0B midpoint | FQ1: $61.5B ± $1.5B |
| Non-GAAP gross margin | 87.0% | FQ1 about 86.25% (management calls it the FY27 low) |
| DRAM / NAND price q/q | High-teens % / about +30% | Management expects more moderate increases in FY27 |
| SCA count / RPO / deposit balance | 26 / about $134B (quarter end, 10-K) to about $150B (Sept 30) / $12.7B | Updated each quarter |
| HBM product mix | FY26 HBM shipments mainly HBM3E 12-high; HBM4 36GB 12-high in volume production, 16-high 48GB sampling [Disclosed, 10-K] | HBM4 share |
| Days of inventory | 129 days | Management expects a decline |
| Capex | FQ4 $10.77B (net) | FQ1 about $11.5B; first half about $25B |
| HBM4 ramp, NVHBM progress | Qualitative | Each earnings call |

## 6. Valuation and estimates

- **Estimates**: this project has no MU financial model yet, so there is no "old estimate → new estimate" comparison. If needed, the next step is a quarterly model driven by SCAs and bit / price assumptions using `equity-research:model-update`.
- **Valuation**: no live share price, so no P/E or other multiples and no price target. For reference: FQ1 guidance implies quarterly non-GAAP EPS of about $38; but current earnings are at a record, so annualizing them understates cycle risk.

## 7. Sources

All retrieved on 2026-11-28.

| Source | Period | Link | Used for |
| --- | --- | --- | --- |
| Micron earnings press release (2026-09-30) | FQ4 FY26 and full-year FY26 | https://investors.micron.com/news/press-release/2026/Micron-Technology-Inc--Reports-Record-Fiscal-Fourth-Quarter-and-Full-Year-2026-Results | Income statement, business units, cash flow, balance sheet, FQ1 guidance (GAAP and non-GAAP) |
| Micron FQ4 FY26 prepared remarks (2026-09-30) | Same | https://s25.q4cdn.com/621799436/files/doc_financials/2026/q4/Q4-FY26-Prepared-Remarks.pdf | DRAM / NAND split, bits and pricing, SCAs / RPO, HBM, capacity timetable, FY27 capex and expense guidance |
| Micron FQ4 FY26 investor presentation | Same | https://s25.q4cdn.com/621799436/files/doc_financials/2026/q4/Q4-26-Earnings-Deck.pdf | Text could not be read this round; not used |
| Micron FQ3 FY26 earnings press release (2026-06-24) | FQ3 FY26, incl. FQ4 guidance | https://www.barchart.com/story/news/2634033/micron-technology-inc-reports-record-results-for-the-third-quarter-of-fiscal-2026 (republished company release) | Prior FQ4 guidance: revenue $50.0B ± $1.0B, gross margin about 86%, non-GAAP EPS $31.00 ± $1.00, GAAP EPS $30.73 ± $1.00 |
| Korea JoongAng Daily (citing LSEG) | FQ4 FY26 consensus | https://www.koreajoongangdaily.com/business/micron-posts-record-earnings-signals-upside-for-samsung-sk-hynix/12900972 | Third-party: revenue consensus $51.07B, EPS consensus $31.61 |
| FXStreet, XTB and other financial press | Same | https://www.fxstreet.com/news/micron-impresses-with-542-billion-in-q4-revenue-202609302015 | Third-party: FQ1 revenue consensus $57.02B (LSEG) |
| Micron FY26 Form 10-K (SEC EDGAR, filed 2026-10-09) | FY26 (ended 2026-09-03, 53 weeks) | https://www.sec.gov/Archives/edgar/data/723125/000072312526000023/mu-20260903.htm | 53-week year, segment basis and All Other, customer concentration, RPO (about $134B), deposit terms, HBM product mix |

No earnings-call text was reproduced; management statements are paraphrased.

## 8. Bilingual summary

**English**: Micron's FQ4 FY26 (ended Sept 3, 2026, a 14-week quarter) revenue of $54.2B topped the high end of guidance and LSEG consensus by 6.2%, with non-GAAP gross margin of 87.0% and EPS of $33.42. DRAM prices rose by a high-teens percentage sequentially and NAND by about 30%, while data-center SSD revenue approached $10B. FQ1 FY27 revenue guidance of $61.5B ± $1.5B is about 8% above consensus, and FY27 capex is being raised. Micron has signed 26 long-term agreements, with about $134B of RPO at quarter end; note the extra week in the quarter and that HBM margins still trail conventional DRAM. Personal research notes, not investment advice.

**中文**：美光 FQ4 FY26（截至 2026-09-03，14 周）营收 542 亿美元，高于指引上限和 LSEG 一致预期 6.2%，Non-GAAP 毛利率 87.0%、EPS 33.42 美元。DRAM 价格环比涨十几个百分点，NAND 涨约 30%，数据中心 SSD 营收接近 100 亿美元。FQ1 FY27 营收指引 615 亿 ± 15 亿美元，高于一致预期约 8%，并上调 FY27 资本开支。已签 26 份长约，季末 RPO 约 1,340 亿美元；需注意本季多一周，以及 HBM 毛利率仍低于常规 DRAM。本文为个人研究笔记，不构成投资建议。
