# GOOGL｜四因子模型相对 SPY 的观点（2026-11-27 起 20 个交易日）

> **模型观点、未经验证、非投资建议 / Model view · unvalidated · not investment advice**

> 基于公开资料生成的模型观点（stock-signal 技能），不是投资建议，也不是买入或卖出的推荐。票数不是概率，这一方法也尚未经过回测验证。

**四因子结论：相对 SPY 中性** — 偏多 0／中性 3／偏空 1／弃权 0。
2026-11-27（半日交易）参考收盘价：GOOGL $274.96，SPY $728.32（Yahoo Finance chart API 日线收盘 [S3]；事实核查时用 moomoo 只读行情的未复权日 K 复核，两者 11-19 至 11-27 的收盘价一致）。2026-12-28 之后可结算。模型：claude-opus-5-5。

## 投票
| 因子 | 相对 SPY 的观点 | 最主要的理由 | 什么情况会改变观点 |
| --- | --- | --- | --- |
| 基本面 | 中性 | 业务仍在快速增长：Q3 2026 营收 1,276 亿美元，同比 +25%；营业利润 406 亿美元，同比 +30%；Google Cloud 营收 307 亿美元，同比 +103%，营业利润率由 23.7% 升至 36.2% [S2][S4]。Cloud 积压订单 5,610 亿美元，其中略超 55% 预计在 24 个月内确认 [S4]。但现金流和融资明显转弱：Q3 资本开支 514 亿美元（+114%），自由现金流 −91 亿美元（TTM 仅 +197 亿），没有回购，改用 ATM 增发（净 124 亿，尚余 276 亿额度）、287 亿美元优先票据和强制可转换优先股融资 [S2]，季后又发行约 60 亿欧元和 60 亿加元票据 [S5][S6]。Q4 指引偏负面：汇率逆风加大、Search 基数更高、第三方算力带来的 Cloud 利润率压力、折旧和能源成本上升 [S4]。期限内没有财报或指引更新，强劲增长与重资本开支、现金消耗和稀释大致相抵。 | 期限内若有公司公告（如 2027 年资本开支细节、恢复回购或暂停 ATM），或出现显示预期下调过多或不足的当前一致预期，会转为偏多或偏空。 |
| 估值 | 中性 | 按 $274.96，EV／TTM 营业利润约 20.6 倍，市销率 7.2 倍 [S3][S7][S2]；对营业利润 +30%、Cloud +103% 且利润率 36.2% 来说并不苛刻 [S2][S4]。按现金口径偏弱：TTM 自由现金流收益率仅 0.6%，Q3 自由现金流 −91 亿美元 [S2][S7]，股价依赖尚未兑现的资本开支回报 [S4]。每股价值被稀释：没有回购、ATM 增发、年初至今 191 亿美元强制可转换优先股，加上新增欧元和加元票据，均未计入约 3.24 万亿美元的 EV，实际倍数略高于 20.6 倍 [S2][S5][S6]。没有远期一致预期、历史区间或同业倍数，无法判断较 52 周高点下跌 31.7% 是否已算便宜；14.4 倍 TTM GAAP 市盈率受股权投资收益扭曲，不可依赖 [S3][S7]。 | 若当前一致预期或历史／同业倍数显示 EV／EBIT 明显低于 Alphabet 自身区间，会转为偏多；若一致预期仍隐含 Q4 增长高于管理层提示的汇率和 Search 基数逆风，会转为偏空。 |
| 动量 | 偏空 | 各个回看期都跑输 SPY：1 个月 −15.37% 对 −5.70%，3 个月 −20.62% 对 −5.10%，12 个月 −13.84% 对 +8.31%，相对强弱分别为 −9.7、−15.5、−22.2 个百分点 [S3]。收盘价较 52 周收盘高点 $402.62（2026-05-13）低 31.7%，SPY 仅低 6.5%，自 5 月中旬以来持续下行 [S3]。财报后 2026-10-29 单日 −12.6%，为 A 类股史上最差一天 [S10]；11-20 创 52 周收盘新低 $265.29，之后仅反弹至 $274.96，11-23 收盘 $282.10 之后高点走低 [S3]。60 日波动率 40.0%（SPY 20.3%），beta 1.25，大盘走弱时下行暴露更大 [S3]。 | 持续收于 11-23 反弹高点约 $282 之上并连续数个交易日跑赢 SPY，会削弱偏空判断；1 个月相对趋势反转则会改变观点。 |
| 风险与催化剂 | 中性 | 2026-11-30 至 2026-12-28 窗口内没有 Alphabet 财报或 2027 年资本开支更新；Q4 财报尚未公布日期，通常在 1 月下旬至 2 月初，最大的公司层面催化剂落在期限外（财报日期本身未经核实）[S2][S4]。期限内有日期的事件只有 12-07 的 0.22 美元股息登记日 [S2] 和 12-08 至 12-09 的 FOMC 会议 [S8]，都不指向方向；beta 1.25、60 日波动率 40.0% 对 SPY 20.3% [S3]，FOMC 冲击可能使 GOOGL 双向波动更大。没有日期的压力偏向下行：ATM 尚余 276 亿美元额度、Q3 无回购 [S2]，持续发债（11-05 的 60 亿欧元 [S5]、11-24 的 60 亿加元 [S6]），长期债务 1,251 亿美元 [S2][S4]，Q4 仍需约 630–730 亿美元资本开支 [S4]。Google 表示将就广告技术案责任认定上诉（是否已提起未核实）[S12]，欧盟 DMA 合规在 8.9 亿欧元罚款后继续 [S11]，但窗口内都没有有日期的触发点。 | 窗口内出现有日期的不利事件（法院裁决、新的欧盟罚款或大额 ATM 增发）会转为偏空；宣布新的回购或有日期的正面产品／Cloud 事件会转为偏多。 |

## 共识与分歧
动量是唯一的偏空票，依据是在 1、3、12 个月全部跑输 SPY 以及财报后的破位；另外三个因子都是中性。基本面、估值和风险都把无回购、ATM 增发和持续发债视为稀释或抛压，基本面和估值都认可 Cloud +103%、利润率 36.2% 的增长，同时都提到 2027 年资本开支将"明显增加"带来的现金压力。基本面和风险都指出期限内没有有日期的财报或指引更新；动量和风险都提到 40.0% 的 60 日波动率和 1.25 的 beta。估值和动量都提到较 52 周高点下跌 31.7%，但估值认为缺少历史和同业倍数，无法据此判断是否已便宜。

## 期限内的关键日期
| 日期 | 事件 | 来源 |
| --- | --- | --- |
| 2026-12-07 | 0.22 美元普通股股息登记日（A／B／C 类），12-14 派付；按 T+1 结算推断除息日同为 12-07，公司未明示 | [S2]，推断 |
| 2026-12-08 至 12-09 | FOMC 会议，附经济预测摘要（宏观事件） | [S8] |
| 2026-12-28 | 期限第 20 个交易日（12 月 25 日休市） | 计算 |
| 2027 年 1 月下旬至 2 月初（推算，期限外） | Q4 2026 财报及 2027 年资本开支细节，尚未公布日期 | 推算，未核实 |

## 未能核实的资料
- 参考收盘价原先只有 Yahoo 一个来源 [S3]（Stooq 返回 JavaScript 机器人校验，未绕过；Nasdaq API 返回 403）。事实核查时用 moomoo 只读行情（history-kline，未复权）复核：GOOGL 与 SPY 在 11-19、11-20、11-23、11-24、11-25、11-27 的收盘价与 Yahoo 完全一致，包括 $274.96 和 $728.32。回报率、波动率和 beta 仍只按 Yahoo 复权序列计算。
- 没有当前一致预期 EPS 或远期市盈率，基本面和估值都无法把指引与市场预期对比；也没有 Alphabet 的历史估值区间或同业倍数。
- Q4 2026 财报日期未找到；除息日为推断，公司未明示。
- 强制可转换优先股的发行日期和转换条款不在财报新闻稿中。
- 10-Q 的法律诉讼和剩余履约义务部分未阅读；积压订单数字来自电话会议。
- S9–S12 四个第三方来源原先来自搜索结果摘要。事实核查时已直接打开 S10（−12.6%，称为 A 类股开始交易 20 多年来最差的一天）和 S11（2026-07-23，8.9 亿欧元）核对；S12 页面返回 403，只能通过多家媒体的搜索摘要确认 2026-09-02 的裁决未要求拆分、Google 表示将上诉；S9 未打开，"Q3 营收不及预期"仅为第三方说法。
- 关于 Gemini 3.5 Pro 延期、AI 人才流失以及欧盟可能再罚款的第三方说法无法确认日期，未作为事实采用。
- 电话会议记录 PDF 抓取工具无法读取，在本地用 pypdf 提取文本。

## 来源
| Id | Source | Period / date | Link | Type |
| --- | --- | --- | --- | --- |
| S1 | SEC EDGAR submissions JSON, CIK 0001652044 | filings through 2026-11-24 | https://data.sec.gov/submissions/CIK0001652044.json | Reported |
| S2 | Alphabet Q3 2026 earnings release (8-K Ex. 99.1, accession 0001652044-26-000080) | quarter ended 2026-09-30; filed 2026-10-28 | https://www.sec.gov/Archives/edgar/data/1652044/000165204426000080/googexhibit991q32026.htm | Reported |
| S3 | Yahoo Finance chart API, GOOGL and SPY daily closes and adjusted closes | 2024-11 to close 2026-11-27 | https://query1.finance.yahoo.com/v8/finance/chart/GOOGL (and /SPY) | Market data |
| S4 | Alphabet Q3 2026 earnings call transcript (company IR, q4cdn PDF) | call 2026-10-28 | https://s206.q4cdn.com/479360582/files/doc_events/2026/Oct/28/2026_Q3_Earnings_Transcript.pdf | Reported / Guidance |
| S5 | 8-K, euro notes closing (accession 0001193125-26-449835) | filed 2026-11-05 | https://www.sec.gov/Archives/edgar/data/1652044/000119312526449835/d174184d8k.htm | Reported |
| S6 | 8-K, Canadian-dollar notes closing (accession 0001193125-26-475973) | filed 2026-11-24 | https://www.sec.gov/Archives/edgar/data/1652044/000119312526475973/d91615d8k.htm | Reported |
| S7 | SEC XBRL companyfacts (EPS, revenue, operating income, net income) | FY2025 10-K; 10-Qs through Q3 2026 | https://data.sec.gov/api/xbrl/companyfacts/CIK0001652044.json | Reported |
| S8 | Federal Reserve FOMC calendar | page last updated 2026-11-18 | https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm | Market data (macro calendar) |
| S9 | AP via NY1, "Google misses revenue expectations…" | 2026-10-28 | https://ny1.com/nyc/all-boroughs/ap-top-news/2026/10/28/google-misses-revenue-expectations-alphabet-stock-sinks-in-early-after-hours-trading | Third-party |
| S10 | Fortune, Alphabet's worst trading day | 2026-10-29 | https://fortune.com/2026/10/29/alphabet-stock-worst-day-sp-500-nasdaq-dow/ | Third-party |
| S11 | European Commission DMA press page, €890M fine | 2026-07-23 | https://digital-markets-act.ec.europa.eu/commission-fines-google-eur890-million-breaches-digital-markets-act-2026-07-23_en | Third-party (regulator; not company filing) |
| S12 | Axios, ad-tech remedies ruling | 2026-09-02 | https://axios.com/2026/09/02/google-ad-tech-antitrust-remedies | Third-party |

## 说明
本文由语言模型按四个因子于 2026-11-29 根据公开资料生成，数字可能有误，请以原始资料为准。本文不是个人理财建议。在积累足够多的结算记录之前，过去的模型观点不能可靠地说明未来收益。
