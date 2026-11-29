# Equity Research｜财报与行业研究

个人的基本面研究笔记：上市公司财报分析、行业概览、同业对比和投资论点跟踪。每份研报有中文原文和完整英文版。

Personal fundamental research notes: earnings analyses, sector overviews and thesis tracking. Every report is available in Chinese and English.

**在线阅读：<https://research.levyquant.ai/#equity>**（Lévy Quant 研究站“财报与行业研究”一栏）。本仓库是研报的源文件和版本记录。

> **不是投资建议。** 本仓库内容是个人研究笔记，不含买卖指令、评级或目标价，也不构成交易指令。数字以公司公开披露（SEC 申报、财报新闻稿、投资者关系资料）为准，可能有错漏，请以原始文件为准。

## 研报目录

| 日期 | 研报 | 期间 | 源文件 | 在线阅读 |
| --- | --- | --- | --- | --- |
| 2026-11-28 | 存储芯片行业概览（HBM／DRAM／NAND）<br>Memory Sector Overview | 各公司截至 2026-11-28 的最近一季 | [中文](sectors/memory/2026-11_memory_sector_overview.md) · [English](sectors/memory/2026-11_memory_sector_overview.en.md) | [中文](https://research.levyquant.ai/?note=er-memory-sector-2026-11&lang=zh) · [English](https://research.levyquant.ai/?note=er-memory-sector-2026-11&lang=en) |
| 2026-11-28 | 美光（MU）FQ4 FY2026 财报分析<br>Micron FQ4 FY2026 Earnings | 截至 2026-09-03 | [中文](coverage/MU/2026-Q4_earnings.md) · [English](coverage/MU/2026-Q4_earnings.en.md) | [中文](https://research.levyquant.ai/?note=er-mu-fy2026-q4&lang=zh) · [English](https://research.levyquant.ai/?note=er-mu-fy2026-q4&lang=en) |
| 2026-11-28 | 英伟达（NVDA）FY2027 Q3 财报分析<br>NVIDIA Q3 FY2027 Earnings | 截至 2026-10-25 | [中文](coverage/NVDA/2027-Q3_earnings.md) · [English](coverage/NVDA/2027-Q3_earnings.en.md) | [中文](https://research.levyquant.ai/?note=er-nvda-fy2027-q3&lang=zh) · [English](https://research.levyquant.ai/?note=er-nvda-fy2027-q3&lang=en) |

每份研报都有中文原文和完整英文版（`*.en.md`），数字、来源和标注逐项一致。Each report has a Chinese original and a full English version (`*.en.md`) with the same figures, sources and labels.

机器可读目录：[`docs/research/index.json`](docs/research/index.json)（schema `equity-research-index/1`）。公开前复核记录：[`docs/PUBLISH_REVIEW_2026-11-28.md`](docs/PUBLISH_REVIEW_2026-11-28.md)。

## 技能 / Skill：stock-signal

[`skills/stock-signal/`](skills/stock-signal/SKILL.md) 是一个 Claude 技能：对单只美股从四个独立因子（基本面、估值、动量、风险与催化剂）判断相对 SPY 的表现，用固定脚本计票，写出带出处的中英文研报，并记入台账以便日后结算命中率。不给买卖建议、目标价或概率。介绍、成本说明与示例：<https://research.levyquant.ai/stock-signal/index.html>。

A Claude skill that runs four independent factor views (fundamentals, valuation, momentum, risk & catalysts) on a US stock versus SPY, tallies their votes with a fixed script, writes a cited note in English and Chinese, and logs each call for later scoring. No buy/sell advice, price targets or probabilities. Overview, costs and an example: <https://research.levyquant.ai/stock-signal/index.html>.

安装 / Install: copy `skills/stock-signal/` to `~/.claude/skills/stock-signal/` (Claude Code), or download the zip from the page above and upload it in your Claude skills settings.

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
skills/stock-signal/                    Claude 技能：四因子模型观点
docs/research/index.json                研报目录
```

## 工具

研报框架参考 Anthropic 官方 `equity-research` 插件的 sector-overview 与 earnings-analysis 技能，并按上面的写作规则改写。

## 相关项目 / Related projects

| 项目 Project | 链接 Link | 说明 Notes |
| --- | --- | --- |
| 研究台 Research Desk | <https://research.levyquant.ai/>（源码 source: [Rexmiao/research-desk](https://github.com/Rexmiao/research-desk)） | 本仓库研报的在线阅读站，另有定性研究笔记 / Reading site for these reports, plus qualitative notes |
| Lévy Quant 总站投研栏 | <https://levyquant.ai/#invest> | 总站“投研”栏目 / Research section of the Lévy Quant hub |
| 个人网站项目页 | <https://rexy.levyquant.ai/projects/research-desk/> | Research Desk · 投研项目介绍 / Project page |
| Alpha Lab 研究目录 | [alpha-trading-lab/docs/research](https://github.com/Rexmiao/alpha-trading-lab/blob/main/docs/research/README.md) | 量化研究记录 / Quantitative research records |
| Lévy Quant 日报 | <https://daily.levyquant.ai/> | 每日简报，“研究”栏链接到本仓库研报 / Daily briefing whose Research section links these reports |
