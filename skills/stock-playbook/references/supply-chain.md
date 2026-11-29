# Play 9: supply-chain geopolitical risk map

Map who a company depends on (foundries, assemblers, suppliers, raw materials) and who it sells to, by country, then measure how concentrated that map is and what a disruption in one country would touch. The script does the arithmetic; your job is to build a network in which **every relationship has a citation**.

## When to use

- "Map NVDA's / AMD's supply chain risk", "how exposed is X to Taiwan", "what if China is cut off", "供应链风险", "地缘政治暴露".
- Fabless and asset-light companies, where the real factories belong to someone else and the filings say where they are.
- Not for: forecasting the probability of a conflict (no made-up probabilities, common.md §5), or valuing the stock (use `dcf` or `valuation-compare`).

## Inputs

Required:
- Company (name, ticker, CIK).

Defaults (state them in the output's Assumptions):
- Filings: the latest 10-K plus any 10-Q filed after it.
- Level weights for relationships without a disclosed share: high 1.0, medium 0.5, low 0.2 (Assumption).
- Country-risk dimensions: conflict, sanctions/export control, policy, each scored 1–5, equal weights. The scores are an **Assumption** you set (or the user's), unless the user supplies a named third-party index, in which case label it **Third-party** with outlet and date.
- Bands: high if composite ≥ 4.0 (`high_risk_threshold`), elevated if ≥ 2.5 (`elevated_threshold`, must be below the high threshold), else low.
- Scenarios: every located country, i.e. every mapped country except the buckets `OTHER`, `UNDISCLOSED`, `UNKNOWN` and `UNMAPPED`.
- Multi-site counterparty without a disclosed split: split by the number of production sites its own source lists (Assumption, stated in `split_label`); equal split only when the source gives one site per country.

## Data

Primary sources, in this order (common.md §1):
1. **The 10-K**, read in full text, not via XBRL. The items that carry this play:
   - Item 1 "Manufacturing" / "Suppliers": named foundries, assemblers, contract manufacturers, and often their countries.
   - Item 1A risk factors: sole- or single-source suppliers, "substantially all", "majority", Taiwan/China wording, export controls.
   - Item 2 Properties: own facilities.
   - Segment / revenue notes: revenue by geography and customer concentration (customers ≥10% of revenue).
   - Related-party / equity-method notes: joint ventures that supply the company, with purchase amounts.
2. **10-Qs filed after the 10-K**: risk-factor updates and new export-control events.
3. **Counterparty filings** (a supplier's own 10-K or 20-F) for where its plants are. These are Reported, but they say where the supplier has plants, not which plant serves your company. Use them for **every** counterparty that files one (foundries such as TSMC, UMC and GF all file 20-Fs); do not map a counterparty's country from the company's own "X-based" wording, which describes where the counterparty is headquartered, not where its plants are. If a counterparty files nothing, map `UNDISCLOSED` and say it was not researched. Large 20-Fs may show only the cover page in a viewer while loading; fetch the document and read its text.
4. **Third-party**: company websites, news, industry trackers. Label every such link Third-party; the script downgrades an edge to Third-party if any cited source is Third-party.

www.sec.gov refuses scripts: read filing text with a browser or web-fetch tool. Note which sentence supports each edge (keep short excerpts with character offsets in `data/`). Web-fetch tools often return a model summary, not the page: re-read anything that carries an edge or a split in full in a browser, and if you could not, say so in the source table. Company websites change; record what the page said on the retrieval date.

**Never infer a relationship from memory.** "Everyone knows Apple uses Foxconn" is not a source. If the filing does not name the counterparty or its country, map the country as `UNDISCLOSED` rather than guessing.

## Steps

1. Find the filings. With the CIK, `https://data.sec.gov/submissions/CIK##########.json` lists forms, dates, accession numbers and primary documents (generic User-Agent). Save it under `data/`.
2. Read the items above and write excerpts to `data/<ticker>_source_excerpts.md`.
3. Build `data/<ticker>_network.json` (schema in `scripts/supply_chain.py --help`):
   - one edge per counterparty and role; `role` is supplier, foundry, assembly, raw_material, customer or revenue_region;
   - `countries`: facility countries (billing country for revenue_region); `UNDISCLOSED` if unknown, `OTHER` for a reported residual such as "Other regions";
   - exactly one of `share` (disclosed fraction), `amount` (disclosed amount, with `totals[role]`), or `level` (high/medium/low, an Assumption);
   - `sole_source: true` (a JSON boolean) only when a source says sole, single, or "all ... from";
   - `source`: one or more source ids; every source needs `id`, `label`, `document`, and should have `url` and `retrieved`. **Edges without a valid source are rejected and not counted.** An edge that cites only Assumption or Calculation sources is not a documented relationship (warning; `--strict` fails).
   - one edge per counterparty and role: a repeated pair is rejected, so do not add an aggregate ("ATMP partners") next to its members;
   - `label` only to weaken a label (for example to Assumption); the script never lets it be stronger than the cited sources;
   - `country_split` with a `split_label` saying where it comes from (a disclosed split, or a site count from the counterparty's own source, labelled Assumption); without one the script splits equally and flags it;
   - in a role, use either disclosed shares/amounts or level weights, not both (`--strict` fails on a mixed role);
   - `country_risk` with `label` ("Assumption" or "Third-party"), `source`, and a short rationale per row. A Third-party table also needs `outlet` and `date`, or `source_id` naming a listed source with url and retrieval date.
4. Run:
   ```
   python scripts/supply_chain.py <output>/data/<ticker>_network.json --strict --out-json <output>/data/<ticker>_supply_chain_result.json --out-md <output>/data/<ticker>_supply_chain_tables.md
   ```
   Add `--chart <output>/data/<ticker>_supply_chain_exposure.png` if the user wants a chart and matplotlib is installed, and `--scenario TW --scenario CN` to limit scenarios. The input may be UTF-8 with or without a BOM; use `--out-json`/`--out-md` rather than shell `>` redirection, which can change the encoding in Windows PowerShell 5.1. Exit code 2 = input error (message on stderr); 3 = `--strict` found a problem listed in `strict_issues` (a rejected edge, an edge citing only Assumption/Calculation sources, a role mixing disclosed shares with level weights, or no accepted edge). Under exit 3 no output files are written; fix the input and re-run.
5. Write the note with the template below, copying tables, scenario rows and the Mermaid block verbatim from the `--out-md` file.
6. Check (common.md §6): every edge's source sentence really says what the edge claims, the revenue amounts match the filing, and the risk table is labelled.

### What the numbers mean

- Results are **per role**. Foundry and assembly are sequential stages, not substitutes, so their weights are never added together.
- `share_of_mapped` = the country's weight ÷ all mapped weight for that role. With level weights it is a relative index that depends on the Assumption weights, not a percentage of spend.
- `disclosed_share` is only filled for edges with a disclosed share or amount; for revenue by geography it is the actual fraction of revenue.
- **Partial coverage.** When every edge of a role is a disclosed share or amount but they add up to less than 100% (typical for customers: only those ≥10% are named), the remainder becomes an `UNMAPPED` bucket. Shares and HHI are then fractions of the whole role, not of the mapped part, and a warning says so. "Customer A 30%" gives HHI 0.58 (remainder as one) / 0.09 (remainder fragmented), not 1.0.
- HHI = Σ share². Two values: buckets (`OTHER`, `UNDISCLOSED`, `UNMAPPED`) counted as one country (upper), or as fully fragmented (lower). Effective number = 1 / HHI upper. Counterparty HHI is given the same way, and is n/a for `revenue_region` (regions are not counterparties).
- Risk-weighted score = share-weighted mean composite over scored countries; the unscored share is shown beside it.
- Scenarios, per role: **allocated** spreads each multi-country edge by its split; **upper bound (located)** counts every edge with a site in that country as fully affected; **upper bound incl. buckets** also adds edges whose site is `UNDISCLOSED`, an `OTHER` residual when the country is not listed separately in that role, and any `UNMAPPED` remainder, because those could be in the country too. The column "Unlocated that could be here" names them. Quote the allocated value with both bounds; none of them is a forecast. A row with "none located" means only a bucket could be in that country.

## Pitfalls

- **Revenue by geography is billing location**, not end demand. Chips billed to a Taiwan ODM may end up in US data centres. Say so whenever you quote it.
- **Supplier countries are not supplier plants.** A counterparty with plants in three countries does not tell you which plant serves this company. A split from its site list is an Assumption and must be listed; say what an alternative split would give when it moves a headline number.
- **Lopsided site lists.** If the counterparty's own page shows 12 sites in one country and 1 in another, a silent 50/50 split misstates both. Use the site count (labelled Assumption) or state the bias. Drop entries that are offices, not production sites, and say so.
- **Old sources.** A joint-venture press release from years ago may name sites that have since changed. Give the date and say it is not restated in the current filing.
- **Undisclosed is information.** Don't drop UNDISCLOSED edges to make the map look tidy; they show what the filing does not tell you.
- **Customer edges.** "Customer A 12%" is unnamed; map it with `countries: ["UNDISCLOSED"]` unless the filing gives a location. If no customer is ≥10%, say so instead of inventing customers.
- **Country-risk scores are opinions.** Never label them Reported. Show the table, who chose it and the rationale, and invite the user to change it.
- **No probabilities, no trading conclusions.** "37.5% of mapped assembly weight is in China" is a fact about the map; "AMD will lose 37.5% of supply" is not.
- **Double counting.** Do not add an aggregate edge ("ATMP partners") alongside the named partners it contains. The script rejects a repeated (counterparty, role) pair and warns if disclosed shares in one role sum above 1, but it cannot see that an aggregate contains differently named members.
- **Stale revenue map.** The by-country revenue table is usually annual. If a later 10-Q gives a different international share, say so next to the annual split.

## Output template (English)

```markdown
# <TICKER> supply-chain geopolitical risk map (<YYYY-MM-DD>)

**What was asked:** <one line>

## Result
<two to four sentences: where the critical stages sit, the largest concentration, the sole-source count, the biggest scenario. Cite sources.>

### Network
<Mermaid block from the script>

### Exposure by role
<tables from the script, per role, with the metric table>

### Scenarios: if a country is disrupted
<scenario table from the script>

### Relationships used
| Counterparty | Role | Countries | Dependency (basis) | Sole source | Label | Sources |
| --- | --- | --- | --- | --- | --- | --- |

## Assumptions
| Assumption | Value | Chosen by |
| --- | --- | --- |
| Level weights | high 1.0 / medium 0.5 / low 0.2 | <user / Claude> |
| Country-risk scores | table below, label Assumption or Third-party | <user / Claude / outlet + date> |
| Country splits | <edges and split basis: site count or equal> | Claude (no split disclosed) |
| Thresholds | high ≥ 4.0, elevated ≥ 2.5 | <user / Claude> |

<country-risk table: country, scores per dimension, composite, rationale>

## What this does not tell you
- <run-specific limits: undisclosed plants, billing vs end demand, qualitative weights, stale sources, what was not researched>

## Sources
| ID | Document | Period | URL | Retrieved |
| --- | --- | --- | --- | --- |

**Notice:** Research and scenario analysis from public data. Not investment advice, not a recommendation to buy or sell, and not a price target. Backtests and scenarios are not forecasts.
```

## Output template (Chinese)

```markdown
# <TICKER> 供应链地缘政治风险图（<YYYY-MM-DD>）

**问题：** <一句话>

## 结果
<两到四句：关键环节在哪些国家／地区、最大集中度、独家来源数量、影响最大的情景，附来源编号。>

### 网络图
<脚本输出的 Mermaid 代码块>

### 按环节的国家暴露
<脚本输出的各环节表格及指标表>

### 情景：某国／地区中断时
<脚本输出的情景表>

### 采用的关系
| 交易对手 | 环节 | 国家／地区 | 依赖程度（依据） | 独家来源 | 标签 | 来源 |
| --- | --- | --- | --- | --- | --- | --- |

## 假设
| 假设 | 取值 | 设定者 |
| --- | --- | --- |
| 定性权重 | 高 1.0／中 0.5／低 0.2 | <用户／Claude> |
| 国家风险评分 | 见下表，标签为 Assumption 或 Third-party | <用户／Claude／机构与日期> |
| 国家分配 | <关系及分配依据：厂址数或等分> | Claude（未披露分布） |
| 阈值 | 高 ≥ 4.0，偏高 ≥ 2.5 | <用户／Claude> |

<国家风险表：国家、各维度分数、综合分、理由>

## 本分析不能告诉你什么
- <本次特有的局限：未披露工厂、开票地与终端需求、定性权重、旧来源、本次未查的内容>

## 来源
| 编号 | 文件 | 期间 | 链接 | 获取日期 |
| --- | --- | --- | --- | --- |

**声明：** 基于公开资料的研究与情景分析，不是投资建议，不是买卖推荐，也不是目标价。回测与情景都不是预测。
```
