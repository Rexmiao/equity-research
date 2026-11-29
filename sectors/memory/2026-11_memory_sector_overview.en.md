# Memory Sector Overview (HBM / DRAM / NAND) | November 2026

> English version. The Chinese original is [`2026-11_memory_sector_overview.md`](2026-11_memory_sector_overview.md); figures, sources and labels are the same in both. If they ever differ, check the primary sources in Section 7.

- Written: 2026-11-28 (New York time) by Claude Code, using the framework of the `equity-research:sector-overview` skill.
- Data cut-off: each company's latest reported quarter as of 2026-11-28 (see the source table in Section 7). Pre-publication review on the same day: added Micron's 10-K and NVIDIA's CFO Commentary, and corrected the RPO definitions and the week-count note. Sector overviews age quickly; check for newer filings before citing.
- Scope: mainly listed companies. Focus on **MU (Micron)** and **SNDK (Sandisk)**; peers **SK hynix**, **Samsung Electronics** and **Kioxia**. Chinese makers such as YMTC and CXMT are discussed qualitatively only; their figures are not verified here.
- These are personal research notes, **not investment advice**, and contain no buy or sell instructions.

**Labels**: [Disclosed] actual figures from company filings or press releases; [Guidance] management expectations; [Third-party] estimates or reports by media or research firms; [Estimate] my own calculation, with the method shown.

---

## 1. Bottom line

The memory industry is in its strongest upcycle on record in 2026. AI-server demand for HBM, high-capacity server DRAM and data-center SSDs, combined with new cleanroom space that only comes online between mid-2027 and 2029, has left DRAM and NAND undersupplied at the same time, and prices have risen sharply. The five major suppliers all posted operating margins of 70%–80% in their latest quarter, far above any previous cycle peak. Each is using multi-year agreements (Micron calls them SCAs; SK hynix and Kioxia call them LTAs) to lock in most of its 2027–2028 capacity. The central debate has shifted from "will this cycle peak" to "how much of the profit level can the long-term agreements hold up" and "what happens when new capacity arrives in bulk from 2028".

## 2. Market structure

### 2.1 Three products, three structures

| Product | Main use | Main suppliers | Structure |
| --- | --- | --- | --- |
| **HBM** (high-bandwidth memory, stacked DRAM) | High-speed memory next to AI accelerators (GPUs / ASICs) | SK hynix, Samsung, Micron | Three-player oligopoly; deep qualification ties with GPU makers; generation changes (HBM3E → HBM4 → HBM4E) are when share gets reshuffled |
| **Conventional DRAM** (DDR5, LPDDR5X, SOCAMM, etc.) | Servers, PCs, phones, autos | Samsung, SK hynix, Micron; CXMT (China) | The three hold the vast majority; HBM consumes wafer capacity and squeezes conventional DRAM supply |
| **NAND flash** (SSDs, phone storage) | Data-center SSDs, phones, PCs, consumer | Samsung, SK hynix (incl. Solidigm), Kioxia, Sandisk, Micron; YMTC (China) | More fragmented than DRAM; Kioxia and Sandisk share fabs (the Flash Ventures joint venture) |

Company-level market shares are not verified against company disclosures here. The HBM share figures seen in search results (SK hynix about 50%, Samsung about 33%, Micron about 18%) are [Third-party] with an unclear basis, **unverified**, and are shown only for scale.

### 2.2 Value chain

Wafer fabrication (front end, the most capital-intensive step) → advanced packaging (TSV stacking for HBM and the base die; from HBM4 the base die may be made at logic foundries — Samsung, for example, said its foundry business benefited from "HBM base-die sales growth" [Disclosed]) → modules / SSD controllers and firmware → OEMs, cloud providers, GPU makers.

Profit is currently concentrated at the front-end manufacturers: the bottleneck is cleanroom space and leading-edge node capacity, not downstream.

### 2.3 Barriers to entry

- **Capital**: Micron's FY26 net capex was about $27.4B [Disclosed]; FY27 first-half capex is expected at about $25B, with the second half higher [Guidance].
- **Technology**: 1γ / 1c-class DRAM nodes, NAND above 300 layers, HBM stacking yields.
- **Time**: new fabs take years from groundbreaking to meaningful output (see the timetable in Section 4.3). This is the main reason the shortage persists.

## 3. Latest quarter: five suppliers side by side

> Bases differ, so **do not compare directly**: Micron and Sandisk report under US GAAP in US dollars with their own fiscal quarters; SK hynix and Samsung report under K-IFRS in Korean won on calendar quarters; Kioxia reports under IFRS in yen with an April fiscal year. Samsung's DS division includes foundry and System LSI and is not pure memory. The table is for scale and direction only.

| Company | Period | Revenue | Operating income | Operating margin | Next-quarter guidance |
| --- | --- | --- | --- | --- | --- |
| Micron MU | FQ4 FY26 (ended 2026-09-03, 14 weeks; FY26 was 53 weeks [10-K]) | $54.23B [Disclosed] | GAAP $43.75B / non-GAAP $44.64B [Disclosed] | GAAP 80.7% / non-GAAP 82.3% [Disclosed] | FQ1 FY27 revenue $61.5B ± $1.5B, non-GAAP gross margin about 86.25% [Guidance] |
| Sandisk SNDK | FQ1 FY27 (ended 2026-10-02) | $11.03B [Disclosed] | GAAP $8.78B / non-GAAP $8.87B [Disclosed] | GAAP 79.6% / non-GAAP 80.4% [Disclosed] | FQ2 revenue $12.2–12.6B, non-GAAP gross margin 84.5%–85.5% [Guidance] |
| SK hynix | Q3 2026 (calendar) | KRW 104.6155 trillion [Disclosed, unaudited] | KRW 83.3338 trillion [Disclosed] | About 80% [Disclosed] | No numeric guidance; says HBM4 becomes its main HBM product in Q4 [Guidance] |
| Samsung Electronics DS division | Q3 2026 (calendar) | KRW 147.1 trillion [Disclosed] | KRW 106.5 trillion [Disclosed] | 72.4% [Estimate: 106.5 ÷ 147.1] | No numbers; says 2027 AI demand will "far exceed" industry supply [Guidance] |
| Kioxia | FY2026 first half (Apr–Sep 2026, IFRS) | JPY 4.2472 trillion [Disclosed]; of which Jul–Sep about JPY 2.48 trillion [Third-party; the half-year report does not break out quarters] | First half JPY 3.2647 trillion [Disclosed] | First half about 76.9% [Estimate: 3.2647 ÷ 4.2472] | Nine-month forecast: revenue JPY 6.7472 trillion, operating income JPY 5.2597 trillion [Guidance], implying Oct–Dec revenue of about JPY 2.5 trillion and operating income of about JPY 2.0 trillion [Estimate: nine-month forecast minus first-half actual] |

Additional points:

- **Micron**: FQ4 DRAM revenue was $39.8B (73% of total), up 27% sequentially, with bit shipments up by a mid-single-digit percentage and prices up by a high-teens percentage; NAND revenue was $14.1B (26%), up 42% sequentially, with bits up about 10% and prices up about 30% [Disclosed, prepared remarks]. FY26 revenue was $133.19B versus $37.38B in FY25 [Disclosed].
- **Sandisk**: data-center revenue was $4.80B, up 61% sequentially and 43.5% of total revenue [Disclosed; share is an Estimate: 4,802 ÷ 11,031]; Edge was $5.83B and Consumer $0.40B, down 29% sequentially [Disclosed]. It announced an 8-for-1 stock split, with split-adjusted trading from November 20; per-share figures in the release are pre-split [Disclosed].
- **SK hynix**: quarter-end cash of KRW 114.5 trillion, borrowings of KRW 15.8 trillion, net cash of KRW 98.7 trillion [Disclosed]; LTAs signed with 14 major customers covering more than 50% of total 2027–2028 capacity, with prices moving with the market inside agreed bands [Disclosed]; ended its review of a Solidigm IPO; about KRW 100 trillion of shareholder returns in 2026 [Disclosed].
- **Samsung**: the Memory business set records for quarterly revenue and operating profit and "significantly" scaled up HBM4 sales [Disclosed]; Memory figures are not disclosed separately. The MX (mobile) and Networks businesses posted a combined operating loss of KRW 0.6 trillion, partly due to cost pressure [Disclosed] — higher memory prices are eroding downstream device profits.
- **Kioxia**: SSD & Storage revenue of about JPY 1.62 trillion, about 65% from data centers [Third-party]; it expects NAND bit growth in the high teens for the rest of 2026 and in the low 20s in 2027 [Third-party report of the company's view]. First-half revenue, operating income and the nine-month forecast were checked against the company's 2026-10-30 half-year report [Disclosed]; the segment figure (SSD & Storage about JPY 1.62 trillion) and the data-center share are still only from third-party reports.

## 4. Drivers and position in the cycle

### 4.1 Demand

1. **AI servers**: Micron expects server unit growth in the high teens in both 2026 and 2027, with memory and storage content per server still rising (larger models, longer context, higher concurrency) [Guidance].
2. **HBM**: Micron said FQ4 HBM revenue grew faster than the company overall, that the vast majority of its 2027 HBM bit supply is under agreement at significantly higher prices year over year, and that the gross-margin gap between HBM and conventional DRAM is narrowing [Disclosed / Guidance]. Micron is working with NVIDIA on the first custom HBM4E (NVHBM) [Disclosed]. SK hynix will run M15X at full capacity by year-end to increase HBM4 output [Guidance].
3. **Data-center SSDs**: KV-cache offload and HDD replacement are driving high-capacity SSDs. Micron's FQ4 data-center SSD revenue was nearly $10B, more than two-thirds of its NAND revenue [Disclosed]; Sandisk's data-center revenue rose 61% sequentially [Disclosed].
4. **Edge and "physical AI"**: Micron says L4-and-above autonomous vehicles carry more than 200GB of memory and several TB of storage [Disclosed (management view)]; this is incremental demand around 2030 and small today.
5. **Weak spots**: PC and phone unit shipments may fall by double digits, though premium models keep industry revenue growing [Micron guidance]; Kioxia expects PC NAND demand to decline in 2027 [Third-party].

### 4.2 Supply: management's bit-growth expectations

| Source | Industry DRAM bits | Industry NAND bits |
| --- | --- | --- |
| Micron [Guidance, 2026-09-30] | 2026 mid-20s %; 2027 and 2028 low-20s %, supply constrained throughout | 2026 low-20s %; 2027 and 2028 mid-20s %, supply constrained throughout |
| Kioxia [Third-party report of the company's view, 2026-11] | — | High teens for the rest of 2026; low 20s in 2027 |
| SK hynix [Guidance, 2026-10-28] | Demand exceeding supply expected to persist through 2030 | Same (no product-level numbers) |

Micron said it has no line of sight to when supply and demand return to balance [Disclosed (paraphrase of management)].

### 4.3 New capacity timetable (company disclosures)

| Company | Project | Expected timing |
| --- | --- | --- |
| Micron | Idaho ID1 DRAM fab | Wafer output from mid-2027 |
| Micron | Idaho ID2 | Late 2028 |
| Micron | First New York fab | Initial wafer output in 2030 |
| Micron | Japan DRAM expansion | Initial output late 2028 |
| Micron | Tongluo, Taiwan | Meaningful shipments mid-2027 |
| Micron | Singapore HBM advanced packaging | Initial output early 2027 |
| Micron | New Singapore NAND fab | Second half of 2028 |
| SK hynix | Yongin Phase 1 | Full operation in 2027; investment to rise "significantly" |
| Samsung | Taylor, Texas (foundry) | Operations start in 2027 |
| Kioxia / Sandisk | Kitakami Fab 3 | Operations start in 2029 [Third-party] |

Micron notes that new fabs take several quarters after first output to become "meaningful" [Disclosed]. So 2027 supply growth comes mainly from node migration, and new cleanroom capacity arrives in bulk from the second half of 2028 — the window where downside risk is most likely [Estimate / judgment].

### 4.4 What the long-term agreements change

- **Micron**: 26 SCAs signed, expected to be more than 35% of its revenue through 2030; three-quarters of that expected revenue has a pricing framework (most with floor and ceiling prices), and the rest is priced periodically at market; customer financial commitments rose to $32B, mostly cash deposits; RPO was about $134B as of 2026-09-03 in the 10-K (about one-quarter expected to be recognized in the next 12 months), and about $150B as of September 30 per the earnings call [Disclosed]. If a customer misses its minimum purchase commitment, Micron may retain all or part of the deposit; nearly all deposits are scheduled to be repaid in 2029–2031 [Disclosed, 10-K]. Management says that even at floor prices, margins would be "meaningfully above" any prior cycle peak [Guidance].
- **SK hynix**: LTAs with 14 customers covering more than 50% of 2027–2028 capacity, typically five years long [Disclosed].
- **Kioxia**: multi-year LTAs cover more than 50% of 2028 output; remaining 2027 capacity is sold out [Third-party].
- **Confirmation from the buyer side**: NVIDIA's supply commitments rose from $279B last quarter to $390B as of 2026-10-25, which the company attributes mainly to multi-year memory procurement [Disclosed, NVIDIA CFO Commentary].

**Interpretation**: agreements priced within bands that move with the market can soften price declines but cannot remove the cycle. Micron's deposit terms protect the seller (deposits can be retained if customers fall short), but the 10-K also warns that these agreements tie up supply and reduce flexibility to respond to market changes [Disclosed]. Full terms of these agreements are not public; the interpretation above is judgment, not disclosure.

## 5. Company notes

### 5.1 Micron (MU) — focus

- **Position**: the only US-based DRAM / HBM maker, spanning HBM, server DRAM, LPDDR and data-center SSDs. Its largest production nodes are 1γ DRAM and G9 NAND [Disclosed].
- **Strengths**: fastest share gains among the three HBM suppliers ([Third-party] claim, unverified); US-based capacity gives customers supply-chain diversification; SCAs provide the best visibility in the sector through cash deposits and RPO.
- **Watch items**: FY26 was a 53-week year (10-K) with the extra week in FQ4, which inflates sequential growth; no single customer was 10% or more of FY26 revenue (one customer was 17% in FY25) [Disclosed]; FQ1 gross margin is expected to be the FY27 low (FY26 incentive pay absorbed into inventory flows out in FQ1) [Guidance]; FY27 capex is rising, mostly for construction.
- Full earnings analysis: `coverage/MU/2026-Q4_earnings.en.md`.

### 5.2 Sandisk (SNDK) — focus

- **Position**: a pure NAND company spun off from Western Digital in 2025, sharing the Flash Ventures fabs with Kioxia. Product lines: Datacenter, Edge (phones / PCs / autos) and Consumer.
- **Strengths**: data-center revenue is rising fast ($269M a year earlier in Q1 FY26, $4.80B this quarter [Disclosed]); very light capex ($54M of PP&E purchases this quarter [Disclosed]; fab investment runs mainly through the joint venture and notes to Flash Ventures).
- **Watch items**: declining Consumer revenue; dependence on the Kioxia joint venture (listed in the company's risk factors [Disclosed]); prepayments under its "NBM" long-term agreements are in operating cash flow, and the company reports an "adjusted free cash flow" that removes them (a $465M deduction this quarter [Disclosed]).

### 5.3 SK hynix

The HBM leader, with HBM4 becoming its main HBM product in Q4 [Guidance]; operating margin about 80% and net cash of nearly KRW 99 trillion [Disclosed]. Net profit of KRW 39.8 trillion was well below operating profit this quarter, and the headline release does not explain the gap (possibly investment gains / taxes, **unverified**). It holds a Kioxia stake and will return this year's realized gains on that investment through a special dividend [Disclosed].

### 5.4 Samsung Electronics

The largest memory maker, also in foundry, System LSI, phones and displays. DS division operating profit was KRW 106.5 trillion, an operating margin of about 72% [Estimate]. The "significant" scale-up of HBM4 sales was the highlight of the quarter, suggesting its lag in HBM qualification over the past two years is narrowing (judgment). Higher memory prices also squeeze its own phone business — an unusual "self-hedge" within one company.

### 5.5 Kioxia

Pure NAND, with a larger data-center SSD share than Sandisk [Third-party]; completed a 3-for-1 stock split on 2026-10-01 [Disclosed]. First-half operating margin about 77% [Estimate]. Building Kitakami Fab 3 with Sandisk.

### 5.6 Chinese makers (qualitative)

CXMT (DRAM) and YMTC (NAND) are constrained by US export controls on advanced equipment, but their capacity growth in mainstream DRAM / NAND affects prices in non-AI markets. Their output and share figures are not verified here.

## 6. Valuation and key debates

### 6.1 Valuation

This project has no live market-data terminal, so this note **does not give P/E, EV/EBITDA or other multiples**. Note that memory stocks have historically looked cheapest on P/E at cycle peaks (when earnings are highest) and most expensive at troughs; whether today's earnings are sustainable decides whether to value on current or normalized earnings. A peer comparison with dated prices and sources would be a separate note.

### 6.2 Bull vs. bear

| Bull case | Bear case |
| --- | --- |
| Long-term agreements lock in more than 50% of 2027–2028 capacity, with price floors | Prices move with the market inside the bands, floors are negotiated, and customers renegotiate in downturns |
| New fabs only ramp from mid-2027 to 2029, so supply stays constrained at least through 2028 | Everyone is expanding at once and supply arrives in bulk from late 2028; every past "this time is different" ended back in the cycle |
| HBM and data-center SSDs are structural new demand | AI capex is concentrated in a few cloud providers, so any slowdown spreads; GPU suppliers' (e.g. NVIDIA's) own demand visibility can change |
| AI value can absorb higher prices | Phones and PCs already show lower shipments and OEM losses from higher costs (Samsung MX); end-demand elasticity is showing |
| Very strong balance sheets, large buybacks and dividends | Capex is being raised at the peak; if demand falls, the new capacity amplifies the downturn |

### 6.3 Upcoming catalysts

| Timing (expected) | Event | Status |
| --- | --- | --- |
| Mid-to-late December 2026 | Micron FQ1 FY27 results (vs. $61.5B guidance) | Date to be confirmed by the company |
| 2026-12-09 | Second anniversary of Micron's CHIPS agreement, after which management says capital returns will increase [Guidance] | Disclosed |
| Late January 2027 | SK hynix and Samsung Q4 2026 results | Dates to be confirmed |
| Late January – early February 2027 | Sandisk FQ2 FY27 results (vs. $12.2–12.6B guidance) | Date to be confirmed |
| Mid-2027 | Micron ID1 and Tongluo start-up; HBM4E progress | Company timetable |
| Ongoing | Effect of NVIDIA's new platform (Vera Rubin) shipments on HBM demand | See `coverage/NVDA/` |

## 7. Sources

All retrieved on 2026-11-28. Figures follow the company documents below; figures with only third-party sources are labeled in the text.

| Source | Period | Link | Notes |
| --- | --- | --- | --- |
| Micron earnings press release | FQ4 FY26 (ended 2026-09-03), published 2026-09-30 | https://investors.micron.com/news/press-release/2026/Micron-Technology-Inc--Reports-Record-Fiscal-Fourth-Quarter-and-Full-Year-2026-Results | Company disclosure |
| Micron prepared remarks | Same | https://s25.q4cdn.com/621799436/files/doc_financials/2026/q4/Q4-FY26-Prepared-Remarks.pdf | Disclosure and guidance; DRAM / NAND split, bits and pricing, SCAs, capacity timetable |
| Micron FY26 Form 10-K (filed 2026-10-09) | FY26 (ended 2026-09-03, 53 weeks) | https://www.sec.gov/Archives/edgar/data/723125/000072312526000023/mu-20260903.htm | Disclosure: 53-week year, RPO, deposit terms, customer concentration |
| NVIDIA Q3 FY27 CFO Commentary | As of 2026-10-25 | https://s201.q4cdn.com/141608511/files/doc_financials/2027/Q327/Q3FY27-CFO-Commentary.pdf | Disclosure: $390B supply commitments, mainly memory procurement |
| Sandisk earnings press release | FQ1 FY27 (ended 2026-10-02), published 2026-10-29 | https://www.sandisk.com/company/newsroom/press-releases/2026/2026-10-29-sandisk-reports-fiscal-first-quarter-2027-financial-results | Disclosure and guidance (pre-split per-share data) |
| SK hynix newsroom | Q3 2026, published 2026-10-28 | https://news.skhynix.com/en/q3-2026-business-results/ | Disclosure, unaudited |
| Samsung Electronics newsroom | Q3 2026 (ended 2026-09-30), published 2026-10-29 | https://news.samsung.com/global/samsung-electronics-announces-third-quarter-2026-results | Disclosure |
| Kioxia Holdings consolidated half-year results (IFRS, English translation, 2026-10-30) | FY2026 first half (2026-04-01 to 09-30) | https://ssl4.eir-parts.net/doc/285A/tdnet/2902678/00.pdf (index: https://www.kioxia-holdings.com/en-jp/ir/library/data.html) | Disclosure: first-half revenue, operating income, nine-month forecast, 3-for-1 split |
| Blocks & Files (Chris Mellor) | Kioxia FY2026 Q2, published 2026-11-02 | https://www.blocksandfiles.com/flash/2026/11/02/kioxias-ssd-revenues-explode/5306907 | Third-party: quarterly revenue, segments, data-center share, LTAs and bit outlook |
| HBM share claims | Unclear | Secondary reports in search results | Third-party, unverified, scale only |

No paid databases were used and no copyrighted text was reproduced; earnings-call content is paraphrased.

## 8. Bilingual summary

**English**: The memory industry is in its strongest upcycle on record in 2026: Micron, Sandisk and SK hynix each posted operating margins near 80% in their latest quarter, and Samsung's DS division about 72%. AI-server demand for HBM, server DRAM and data-center SSDs, combined with new fabs that only start output between mid-2027 and 2029, has left both DRAM and NAND undersupplied. Suppliers have locked more than half of 2027–2028 capacity into multi-year agreements priced within negotiated bands. Key risks are a wave of new capacity from late 2028 and weakening phone and PC demand as prices rise. Personal research notes, not investment advice.

**中文**：2026 年存储行业处在有记录以来最强的景气阶段，美光、闪迪、SK 海力士最近一季营业利润率都在 80% 左右，三星 DS 部门约 72%。AI 服务器对 HBM、服务器 DRAM 和数据中心 SSD 的需求，加上新厂要到 2027 年中至 2029 年才陆续投产，使 DRAM 和 NAND 同时紧缺。各家用多年长约锁定 2027–2028 年过半产能，价格在约定区间内随市调整。核心风险是 2028 年下半年起新产能集中释放，以及手机、PC 需求已因涨价走弱。本文为个人研究笔记，不构成投资建议。
