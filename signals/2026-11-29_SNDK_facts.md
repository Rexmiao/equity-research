# SNDK (Sandisk Corporation) — fact sheet

> **模型观点、未经验证、非投资建议 / Model view · unvalidated · not investment advice**

- Built: 2026-11-29. Horizon: 20 trading days from the reference close of 2026-11-27, ending 2026-12-28 (Calculation: Nov 30, Dec 1–24 and Dec 28 are 20 NYSE sessions; Dec 25 is a market holiday).
- Benchmark: SPY. Every figure carries a source id; types are Reported, Guidance, Market data, Third-party, Calculation.
- SEC CIK: 0002023554 (EDGAR entity search returned "Sandisk Corp (SNDK)" [S6]; the submissions JSON confirms the name and fiscal-year end of 07-02 [S6]).
- **Share basis: all per-share figures and prices below are on a post-split basis** unless marked "pre-split". Sandisk did an 8-for-1 forward split; split-adjusted trading began 2026-11-20 [S4]. The company's release and guidance are stated pre-split [S1]; I divide them by 8 (Calculation).

## 1. Reference closes (same date)

| Item | Value | Source |
| --- | --- | --- |
| SNDK close, 2026-11-27 (half-day session) | $85.36 | [S8] Market data; matched by [S7] |
| SPY close, 2026-11-27 | $728.32 | [S8] Market data; matched by [S7] |

- moomoo history K-line [S8] and the Yahoo Finance chart API [S7] both give $85.36 (Yahoo `regularMarketPrice`, data time 2026-11-27 13:00 ET) and $728.32. The prior SNDK close was $73.61 (+15.96% on the day) [S8].
- Yahoo's daily SNDK bars for 2026-11-20 through 11-25 are empty (null close), apparently around the split, and the 11-27 daily bar also has a null close. SNDK statistics therefore use the moomoo split-adjusted (forward-adjusted) daily series [S8]. Where both feeds have a value in the last 30 sessions, they match to within $0.02 on the split-adjusted basis.

## 2. Latest reported quarter: FQ1 FY27 (quarter ended 2026-10-02)

Fiscal calendar: FY26 ended 2026-07-03. FY27 is 52 weeks, ending 2027-07-02, and FQ1 FY27 was 13 weeks (2026-07-04 to 2026-10-02) [S2]. FQ2 FY27 presumably ends around 2027-01-01; that is my inference, not stated.

| $M unless noted (Reported, [S1]; revenue, net income and GAAP EPS cross-checked to XBRL [S5]) | FQ1 FY27 | FQ4 FY26 | FQ1 FY26 |
| --- | --- | --- | --- |
| Revenue | 11,031 | 8,965 | 2,308 |
| Gross margin, GAAP / non-GAAP | 85.0% / 85.1% | 84.6% / 84.6% | 29.8% / 29.9% |
| Operating margin, GAAP / non-GAAP | 79.6% / 80.4% | 78.5% / 79.2% | 7.6% / 10.6% |
| Net income, GAAP / non-GAAP | 8,101 / 7,624 | 6,903 / 6,162 | 112 / 181 |
| Diluted EPS, GAAP / non-GAAP, pre-split | $52.60 / $49.51 | $43.97 / $39.25 | $0.75 / $1.22 |
| Diluted EPS, GAAP, post-split | $6.58 (10-Q pro forma [S2]) | $5.50 (Calculation, ÷8) | $0.09 [S2] |

- Growth (Calculation from [S1]): revenue +23.0% q/q and +378% y/y.
- End markets [S1]:
  - Datacenter $4,802M, +61% q/q (from $2,977M), 43.5% of revenue (Calculation).
  - Edge $5,832M, +7% q/q, +320% y/y.
  - Consumer $397M, −29% q/q, −39% y/y.
- Cash flow [S1]: operating cash flow $6,363M, capex $54M, FCF $6,309M (adjusted FCF $5,696M).
- Balance sheet at 2026-10-02 [S2][S5]:
  - Cash $5,136M plus $70M of time deposits. No borrowings: the term loan was repaid on 2026-03-04, and the $1.5B revolver is undrawn.
  - Equity $18,134M.
  - Kioxia/Flash Ventures exposure: the 10-Q gives a maximum estimable loss of $2,944M, and net payments to Flash Ventures were $941M in the quarter.
- Capital return [S1][S2]:
  - $5.0B spent repurchasing about 3.2M pre-split shares in the quarter, and 6.0M over two quarters, about 4% of shares.
  - Programs authorised: $6.0B (2026-04-30) plus $14.0B (2026-08-05). Remaining at 2026-10-02: $10.5B.
  - No dividend.
- Shares [S2][S5]:
  - 142,289,365 pre-split shares outstanding at 2026-10-26, which is 1,138,314,920 post-split (Calculation). The same figure appears as moomoo issued_shares [S8].
  - FQ1 diluted weighted shares were 154M pre-split; 10-Q pro forma diluted is 1,232M post-split.
- Concentration [S2]: two customers were each 12% of FQ1 revenue.

## 3. Guidance: FQ2 FY27 (from [S1], stated pre-split)

| Guidance | GAAP | Non-GAAP |
| --- | --- | --- |
| Revenue | $12.2B – $12.6B | $12.2B – $12.6B |
| Gross margin | 84.4% – 85.4% | 84.5% – 85.5% |
| Opex | $677M – $745M | $540M – $560M |
| Tax rate | N/A | 14.3% |
| Diluted EPS (~151M pre-split shares) | N/A | $55.00 – $57.00 pre-split = **$6.875 – $7.125 post-split** (Calculation) |

- Calculation: the revenue midpoint of $12.4B is +12.4% q/q and the non-GAAP EPS midpoint is +13% q/q. Gross margin is guided roughly flat.
- The release gives no full-year guide. CEO commentary [S1] (Guidance/qualitative): "robust and growing demand for our products" and "growing and durable free cash flow".
- The 2026-11-18 Morgan Stanley Asia Pacific Summit and the 2026-10-29 earnings-call remarks were **not read**: no transcript was retrieved.

## 4. Material events since the latest periodic report (10-Q filed 2026-10-30)

From the EDGAR submissions index for CIK 0002023554 [S6]:

- **8-K filed 2026-11-18** (Item 5.07; meeting 2026-11-17) [S3]. Annual meeting results:
  - All eight directors were elected. CEO David Goeckeler received 89.24M votes for and 3.18M against. Necip Sayiner had the most opposition, with 7.94M against.
  - Say-on-pay was approved (88.78M for / 3.82M against), and KPMG was ratified as auditor for FY27.
  - Routine; no management or guidance change.
- **8-K filed 2026-11-19** (Items 5.03 and 9.01) [S4]. A charter amendment effected the 8-for-1 forward split and raised authorised shares from 450M to 3.6B. It took effect 2026-11-19 at 4:01 p.m. ET, with split-adjusted trading from 2026-11-20. The split was first announced in the 8-K of 2026-10-29 (Item 8.01, record date 2026-11-09) [S1].
- These are the **only two 8-Ks** since the 10-Q. The results 8-K (Items 2.02, 8.01 and 9.01) was filed 2026-10-29, one day before the 10-Q [S1].
- Other filings since the 10-Q [S6], none of which I read:
  - Schedule 13G/A on 2026-11-06.
  - Forms 4 on 2026-11-03, 11-17, 11-19 (seven filings) and 11-24 (five filings).
  - Forms 144 (planned insider sales) on 2026-11-23 (two filings).
- Company press release [S9]: on 2026-11-16 Sandisk announced investor-conference appearances (see section 7).
- Third-party price narrative, not company events:
  - Trefis says the 2026-11-05 −22.3% day was part of a chip sell-off, and the 2026-11-13 drop came with no company announcement [S12].
  - Motley Fool ties the 11-13 decline to news about Nvidia's CEO [S13].
  - Trefis says Wells Fargo cut its price target after the 10-29 report [S12].
  - All of these come from search snippets I could not verify, and no company filing supports any cited cause.

## 5. Price action vs SPY (Market data [S8] for SNDK; [S7] for SPY price returns; Calculation on closes ending 2026-11-27)

| Metric | SNDK (split-adjusted) | SPY |
| --- | --- | --- |
| 1-month return (from 2026-10-27 close) | −47.7% (163.105 → 85.36; pre-split $1,304.84) | −5.4% (769.66 → 728.32) |
| 3-month return (from 2026-08-27) | −54.0% (185.619 →) | −5.5% (771.10 →); −5.3% total return [S8 adjusted] |
| 12-month return (from 2025-11-26) | +217.6% (26.88 →) | +7.2% (679.68 →); +8.3% total return [S8 adjusted] |
| 52-week high close | $291.875 on 2026-06-25 (pre-split $2,335.00); now −70.8% | $779.09 on 2026-10-06; now −6.5% |
| 52-week intraday high | $294.30 on 2026-06-22; now −71.0% | $781.62 on 2026-10-06 |
| 52-week low close | $24.30 on 2025-12-03 | $631.97 on 2026-03-30 |
| Realised vol, annualised (log returns) | 20d 159.9% / 60d 110.4% / 252d 113.4% | 20d 32.4% / 60d 20.3% / 252d 15.0% |
| 252-day beta to SPY (daily log returns) | 3.86 (correlation 0.51) | — |

- moomoo shows beta 3.05 [S8]. Its method is not stated, so it is labelled Third-party.
- Notable daily moves, SNDK vs SPY (Calculation from [S8]):
  - 2026-10-30: −13.5% vs −1.8%, the first session after the FQ1 report.
  - 2026-11-05: −22.3% vs −4.4%.
  - 2026-11-11: +13.7%.
  - 2026-11-20: −16.1% vs −3.6%, the first post-split session.
  - 2026-11-23: +10.7% vs +4.7%.
  - 2026-11-24: −11.1%.
  - 2026-11-25: −5.6%.
  - 2026-11-27: +16.0% vs +1.6%.
- SNDK fell on 15 of the 22 sessions from 10-28 to 11-27 (Calculation). The broad market is also unusually volatile: SPY's 20-day volatility is 32%.

## 6. Valuation (price date 2026-11-27, close $85.36)

| Measure | Value | Basis |
| --- | --- | --- |
| Market cap | ≈ $97.17B | Calculation: 85.36 × 1,138.3M post-split shares [S2]. moomoo shows $97.17B [S8] |
| EV | ≈ $91.96B | Calculation: market cap − cash $5.136B − time deposits $0.07B, with no debt at 2026-10-02 [S2]. Ignores buybacks after the quarter and the Kioxia commitments |
| Trailing-4Q P/E, GAAP | ≈ 5.4× | Calculation: TTM diluted EPS = (FY26 $73.76 − FQ1 FY26 $0.75 + FQ1 FY27 $52.60) ÷ 8 = $15.70 [S5]. moomoo PE TTM 5.44× [S8] |
| P/E on FY26 GAAP EPS | 9.26× | Calculation: 85.36 ÷ ($73.76 ÷ 8) [S5]. FY26 ended 2026-07-03 |
| P/E on annualised FQ2 non-GAAP guide | ≈ 3.0× | Calculation: 85.36 ÷ (4 × $7.00). A crude run-rate, not a forecast |
| EV / TTM revenue | ≈ 3.2× | Calculation: TTM revenue = 20,248 − 2,308 + 11,031 = $28.97B [S5] |
| EV / annualised FQ2 revenue guide | ≈ 1.85× | Calculation: 91.96 ÷ (4 × 12.4) |
| FCF yield, annualised FQ1 | ≈ 26% | Calculation: 4 × $6.309B ÷ $97.17B. Crude run-rate |
| P/B | 5.36× | Calculation: equity $18.134B ÷ 1,138.3M shares = $15.93 per share [S2]. moomoo shows 5.358× [S8] |
| Dividend yield | 0% | No dividend [S1] |

- Consensus estimates for FQ2 FY27 were not retrieved (Third-party, unavailable).

## 7. Dated catalysts inside the horizon (2026-11-30 → 2026-12-28)

Trading-day numbers count from 2026-11-30 as day 1 (Calculation).

Company events. The company release lists these management conference presentations [S9]; no guidance update is announced for them:

| Date (ET) | Event | Trading day |
| --- | --- | --- |
| Wed 2026-12-02, 12:15 p.m. | UBS 30th Annual Global Technology and AI Conference | day 3 |
| Wed 2026-12-09, 8:00 a.m. | Nasdaq 55th London Investor Conference | day 8 |
| Thu 2026-12-10, 12:20 p.m. | Barclays 24th Annual Global Technology Conference | day 9 |

- **No Sandisk earnings date falls inside the horizon.** FQ2 FY27 presumably ends around 2027-01-01. No date for its report has been announced in any filing or release I found, and past cadence puts it at late January or later. That is an inference.

Peer and industry events (read-through):

| Date | Event | First reaction | Source |
| --- | --- | --- | --- |
| Wed 2026-12-09, after close (call 5:00 p.m. ET) | Broadcom FQ4 FY26 results (quarter end about 2026-11-01, inferred from Broadcom's fiscal calendar; the release does not state it) | 2026-12-10, day 9 | Broadcom release dated 2026-11-09 via Finviz [S10]. Broadcom IR returned 403 |
| Thu 2026-12-17, call 2:30 p.m. MT = 4:30 p.m. ET | Micron FQ1 FY27 results | 2026-12-18, day 15 | Micron release dated 2026-11-19 [S11]. Micron is a memory peer |

Macro and market structure:

- 2026-12-08/09: FOMC meeting, with a Summary of Economic Projections [S14]. The decision comes on 12-09, day 8.
- 2026-12-18: third-Friday quarterly options and futures expiry (Calculation from the calendar, day 15). S&P quarterly rebalances usually take effect after this date. Sandisk is reportedly already in the S&P 500 and the Nasdaq-100 (Third-party search snippets, unverified), so no index-add event is identified.

## 8. Key risks (company-stated unless labelled)

- NAND pricing and cycle: revenue rose 378% y/y and gross margin went from 30% to 85% in a year [S1]. Margins this high are exposed to any turn in NAND prices.
- Supply structure: wafer supply comes through the Kioxia Flash Ventures JVs. Binding purchase orders run up to three months, and maximum estimable loss exposure is $2.94B [S2].
- Customer concentration: two customers were each 12% of FQ1 revenue [S2].
- Event and volatility risk:
  - 20-day realised volatility is about 160% and 252-day beta about 3.9 [S8]; the stock is −71% from its June high.
  - Peer prints from Broadcom (12-09) and Micron (12-17) fall inside the horizon.
  - The split raises retail share counts, and insider Form 144 filings appeared on 11-23 (contents not read).

## 9. Source failures and gaps

- www.sec.gov blocks scripts (company_tickers.json returned 403). CIK, submissions and XBRL came from efts/data.sec.gov. Filing texts were read through the web-fetch tool, which summarises: figures were cross-checked against XBRL where possible [S5].
- The 10-Q was read through a summarising fetch. Part II Item 1A (any changes to risk factors) was not captured, and the monthly issuer-repurchase table was not read.
- Yahoo daily SNDK bars for 2026-11-20 to 11-27 are null [S7], so moomoo was the primary SNDK series and Yahoo corroborated via `regularMarketPrice` and the earlier bars.
- The Broadcom IR page returned 403. Its date comes from a Finviz copy of the Broadcom release [S10].
- The Sandisk conference schedule comes from a Finviz copy of the company's 2026-11-16 release [S9]; the original Business Wire/Sandisk newsroom page for it was not found.
- Not read: earnings-call transcript, Morgan Stanley conference remarks, Forms 4/144, Schedule 13G/A. No consensus estimates. No sell-side figures are verified.
- The FQ2 FY27 period end and the next earnings date are not stated by the company.

## Sources (retrieved 2026-11-29)

| Id | Source | Period / date | Link | Type |
| --- | --- | --- | --- | --- |
| S1 | Sandisk FQ1 FY27 press release (8-K Ex. 99.1, filed 2026-10-29) and 8-K Items 2.02/8.01 | quarter ended 2026-10-02; FQ2 FY27 guidance; split announcement | https://www.sec.gov/Archives/edgar/data/2023554/000162828026068243/sndkq1-27ex991xpressrelease.htm (8-K: .../sndk-20261029.htm) | Reported / Guidance |
| S2 | Sandisk Form 10-Q for FQ1 FY27 (filed 2026-10-30) | quarter ended 2026-10-02 | https://www.sec.gov/Archives/edgar/data/2023554/000162828026068601/sndk-20261002.htm | Reported |
| S3 | Sandisk 8-K, Item 5.07 (filed 2026-11-18) | annual meeting 2026-11-17 | https://www.sec.gov/Archives/edgar/data/2023554/000162828026074848/sndk-20261117.htm | Reported |
| S4 | Sandisk 8-K, Items 5.03/9.01 (filed 2026-11-19) | split effective 2026-11-19 4:01 p.m. ET | https://www.sec.gov/Archives/edgar/data/2023554/000162828026075127/sndk-20261119.htm | Reported |
| S5 | SEC XBRL companyfacts, CIK 0002023554 | FY24–FQ1 FY27 | https://data.sec.gov/api/xbrl/companyfacts/CIK0002023554.json | Reported |
| S6 | SEC EDGAR submissions JSON and EDGAR entity search | filings through 2026-11-24 | https://data.sec.gov/submissions/CIK0002023554.json ; https://efts.sec.gov/LATEST/search-index?keysTyped=SNDK | Reported (filing index) |
| S7 | Yahoo Finance chart API, daily OHLC, SNDK and SPY (plus SNDK 5d hourly and split event 8:1) | 2025-02 → 2026-11-27 | https://query1.finance.yahoo.com/v8/finance/chart/SNDK?range=2y&interval=1d (same for SPY) | Market data |
| S8 | moomoo CLI (read-only quote): history-kline US.SNDK / US.SPY (forward-adjusted and unadjusted) and snapshot US.SNDK | data_date 2026-11-27 | local moomoo CLI, quote:read | Market data / Third-party (beta) |
| S9 | Sandisk release "Sandisk Announces Participation in Investor Conferences" (Finviz copy) | released 2026-11-16 | https://finviz.com/news/423698/sandisk-announces-participation-in-investor-conferences | Company announcement (via third-party host) |
| S10 | Broadcom release "Broadcom Inc. to Announce Fourth Quarter and Fiscal Year 2026 Financial Results on Wednesday, December 9, 2026" (Finviz copy) | released 2026-11-09 | https://finviz.com/news/418980/broadcom-inc-to-announce-fourth-quarter-and-fiscal-year-2026-financial-results-on-wednesday-december-9-2026 | Company announcement (via third-party host) |
| S11 | Micron release "Micron Technology to Report Fiscal First Quarter Results on December 17, 2026" | released 2026-11-19 | https://investors.micron.com/news/press-release/2026/Micron-Technology-to-Report-Fiscal-First-Quarter-Results-on-December-17-2026/ | Company announcement (peer) |
| S12 | Trefis SNDK articles (2026-11-10, 2026-11-16) and data page | 2026-11 | https://www.trefis.com/stock/sndk/articles/625291/what-just-happened-to-sandisk-stock/2026-11-16 | Third-party (via search snippet; not fetched) |
| S13 | Motley Fool, "Why Sandisk stock is falling today" | 2026-11-13 | https://fool.com/investing/2026/11/13/why-sandisk-stock-is-falling-today | Third-party (via search snippet; not fetched) |
| S14 | Federal Reserve FOMC meeting calendar | 2026–2027 | https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm | Official calendar |
