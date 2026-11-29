# Data sources and citation

Use whatever tools the session has. Prefer primary sources; mark everything else.

## Where to look (in order of preference)

1. **SEC EDGAR** (US companies) — free and authoritative.
   - Filing index: `https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=<CIK or ticker>&type=10-Q`
   - Structured financials (XBRL): `https://data.sec.gov/api/xbrl/companyfacts/CIK<10-digit CIK>.json`
   - Recent events: list every 8-K filed since the latest 10-Q/10-K (`type=8-K` in the filing index) and read the ones about leadership, guidance, investigations, deals or results. These are the most common source of facts that news coverage gets out of date.
   - SEC asks automated clients to send a descriptive User-Agent; use a generic one (for example `stock-signal research tool`), not the user's personal email unless they ask.
2. **Company investor-relations pages** — earnings press releases, CFO commentary, prepared remarks, presentations. Many are PDFs; if a fetch tool cannot read a PDF's text, download it and open it directly.
3. **Market data** — the latest close, returns and 52-week range, for the ticker **and for SPY** on the same dates.
   - If the session has a market-data tool or skill (for example a broker's read-only quote tool), use it and cite it.
   - Otherwise use a public quote page you can cite (exchange or a major financial site), and record the exact date of the close.
   - Never take a price from memory.
4. **News and third-party estimates** — consensus, sell-side analyst commentary, industry data. Always label as third-party, and name the outlet and date.

## Citation format in the fact sheet

```markdown
## Sources (retrieved YYYY-MM-DD)
| Id | Source | Period / date | Link | Type |
| --- | --- | --- | --- | --- |
| S1 | NVIDIA Q3 FY27 press release (8-K Ex. 99.1) | quarter ended 2026-10-25 | https://... | Reported |
| S2 | Closing price, NASDAQ | close 2026-11-27 | https://... | Market data |
| S3 | Consensus revenue, Reuters citing LSEG | as of 2026-11-17 | https://... | Third-party |
```

Types: Reported, Guidance, Market data, Third-party, Calculation (give the formula).

## Things that often go wrong

- **Fiscal calendars.** NVIDIA's fiscal 2027 is roughly calendar Feb 2026 – Jan 2027; Micron's fiscal year ends around the start of September. Always print the period end date.
- **Extra weeks.** 52/53-week years put a 14-week quarter in some years, which inflates sequential growth. Check the filing.
- **GAAP vs non-GAAP.** Never compare one company's GAAP margin with another's non-GAAP margin without saying so; companies also change their non-GAAP definitions.
- **Stale or cached pages.** Note the retrieval date; if two sources disagree, show both.
- **Splits.** Per-share data before and after a split are not comparable; say which basis you use.
