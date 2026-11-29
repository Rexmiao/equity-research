# 公开前复核记录（2026-11-28）

范围：首批三份研报与 `docs/research/index.json`。目标仓库 `Rexmiao/equity-research`（**尚未创建**，由用户在 GitHub 上新建并加入现有 GitHub App 的 Selected repositories）。本次没有建仓库、没有推送。

## 1. 数字复核

| 研报 | 补读的一手资料 | 结果 |
| --- | --- | --- |
| `sectors/memory/2026-11_memory_sector_overview.md` | 美光 FY26 10-K；NVIDIA Q3 FY27 CFO Commentary；铠侠 2026-10-30 半年度财报（IFRS 英文译本） | 美光周数（FY26 为 53 周）已核实；RPO 改为两个口径（10-K 季末约 1,340 亿美元／电话会 9 月 30 日约 1,500 亿美元）；补充押金条款与 NVIDIA 存储采购承诺；铠侠上半年营收、营业利润、九个月预测改为公司披露。铠侠单季营收、分部、数据中心占比、LTA 与位元展望仍只有第三方来源，已保留标注 |
| `coverage/MU/2026-Q4_earnings.md` | 美光 FY26 10-K（2026-10-09 提交） | 14 周季度已由 10-K 的 53 周财年确认；部门差额来自 All Other；部门利润不含未分配项（主要是股权激励），口径已说明；FY26 无 10% 以上客户；押金条款（客户未达最低采购量时美光可保留）与返还时间（2029–2031）已补充；RPO 修正 |
| `coverage/NVDA/2027-Q3_earnings.md` | CFO Commentary、电话会文字稿（公司投资者关系页）、2026-11-12 与 2026-11-23 两份 8-K | **重大更正**：黄仁勋 11-11 辞任后已于 11-23 复职，独立委员会调查继续；网络收入超过 210 亿美元、FY28 约 75% 增长、Hyperscale／ACIE 拆分改为公司来源；补充中国 Hopper 24 亿美元、Rubin 首季近 200 亿美元、毛利率原因、供应承诺 3,900 亿美元、担保 1,180 亿美元、DSO 64 天。删除了 The Next Platform、SDxCentral 的二手数字。**本季 10-Q 截至 2026-11-28 尚未提交到 EDGAR**，提交后再核对 |

一致预期仍只有媒体转述（无数据终端），已在两份财报分析中标注。

## 2. 公开前检查

| 检查项 | 存储概览 | MU | NVDA |
| --- | --- | --- | --- |
| 不复制受版权保护原文（电话会、付费报告只意译，引用极短） | 通过 | 通过 | 通过（电话会文字稿版权属 Bloomberg，正文只有意译） |
| 无买卖指令、评级、目标价 | 通过 | 通过 | 通过 |
| 每份末尾有来源表（链接、期间、检索日期） | 通过 | 通过 | 通过 |
| 区分披露／指引／第三方／推算 | 通过 | 通过 | 通过 |
| 无本机路径、账户、凭据、个人信息 | 通过（只有仓库内相对路径） | 通过 | 通过 |

扫描方法：对三份 Markdown 搜索买卖／评级／目标价相关词、Windows 盘符路径、Dropbox、邮箱、token／password 等关键词；命中项均为“不给评级与目标价”的说明或信用评级事实，不是投资建议。

## 3. 推送的文件（用户 2026-11-28 确认“按建议推”）

- `README.md`（已改写为公开版，去掉与其他项目关系的内容）
- `sectors/memory/2026-11_memory_sector_overview.md`
- `coverage/MU/2026-Q4_earnings.md`
- `coverage/NVDA/2027-Q3_earnings.md`
- `docs/research/index.json`
- 本文件

不推送：`AGENTS.md`、`PROJECT_STATUS.md`、`docs/DIGEST_HANDOFF.md`（含本机工作约定与跨项目进度）、`digest-feed/`（已被 `index.json` 取代）。

## 4. 推送结果（2026-11-28）

1. 6 个文件已推送到 `Rexmiao/equity-research` 的 `main`；线上文件与本机文件的 SHA-256 逐个一致，6 个 `blob/main/...` 链接均返回 HTTP 200。
2. 之后把 `index.json` 三条的 `status` 改为 `published`，并删去 note 里“仓库尚未创建”的说明。
3. 日报正式发送仍需用户另行同意。
