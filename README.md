# Equity Research｜财报与行业研究

个人的基本面研究笔记：上市公司财报分析、行业概览、同业对比和投资论点跟踪。中文为主，每份研报末尾附中英双语摘要。

**在线阅读：<https://research.levyquant.ai/#equity>**（Lévy Quant 研究站“财报与行业研究”一栏）。本仓库是研报的源文件和版本记录。

> **不是投资建议。** 本仓库内容是个人研究笔记，不含买卖指令、评级或目标价，也不构成交易指令。数字以公司公开披露（SEC 申报、财报新闻稿、投资者关系资料）为准，可能有错漏，请以原始文件为准。

## 研报目录

| 日期 | 研报（源文件） | 期间 | 在线阅读 |
| --- | --- | --- | --- |
| 2026-11-28 | [存储芯片行业概览（HBM／DRAM／NAND）](sectors/memory/2026-11_memory_sector_overview.md) | 各公司截至 2026-11-28 的最近一季 | [research.levyquant.ai](https://research.levyquant.ai/?note=er-memory-sector-2026-11) |
| 2026-11-28 | [美光（MU）FQ4 FY2026 财报分析](coverage/MU/2026-Q4_earnings.md) | 截至 2026-09-03 | [research.levyquant.ai](https://research.levyquant.ai/?note=er-mu-fy2026-q4) |
| 2026-11-28 | [英伟达（NVDA）FY2027 Q3 财报分析](coverage/NVDA/2027-Q3_earnings.md) | 截至 2026-10-25 | [research.levyquant.ai](https://research.levyquant.ai/?note=er-nvda-fy2027-q3) |

机器可读目录：[`docs/research/index.json`](docs/research/index.json)（schema `equity-research-index/1`）。公开前复核记录：[`docs/PUBLISH_REVIEW_2026-11-28.md`](docs/PUBLISH_REVIEW_2026-11-28.md)。

## 写作规则

- **来源**：每份研报末尾列出来源（链接、文件期间、检索日期）。
- **标注**：区分〔披露〕公司实际数字、〔指引〕管理层预期、〔第三方〕外部估计或报道、〔推算〕本人计算（附算法）。
- **期间**：写明财年／财季（例如 NVIDIA 财年与日历年不同），不把指引当实际，不混用 GAAP 与 Non-GAAP。
- **版权**：不复制付费报告或电话会全文，管理层表述只做意译。

## 覆盖范围

NBIS、AVGO、AMD、GOOGL、NVDA、SNDK、MU；Anthropic 未上市，只做行业与竞争格局研究，数字均标明是媒体报道还是公司披露。

## 目录结构

```
coverage/<TICKER>/YYYY-QN_earnings.md   某一季财报分析（季度按公司财年）
sectors/<sector>/                       行业概览
docs/research/index.json                研报目录
```

## 工具

研报框架参考 Anthropic 官方 `equity-research` 插件的 sector-overview 与 earnings-analysis 技能，并按上面的写作规则改写。
