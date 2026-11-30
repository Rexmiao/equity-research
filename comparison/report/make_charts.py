#!/usr/bin/env python3
"""Draw the charts for the method-comparison report from saved results (no network).

Inputs (relative to the comparison folder):
  backtest_data/results/B_default.json, A_min5.json   factor_backtest.py outputs
  ../signals/ledger.jsonl                              round-1 readings
Outputs: report/fig1..fig4 in Chinese (_zh.png) and English (_en.png), plus
report/chart_data.json with every number plotted, so the figures can be checked.

Palette (validated with the dataviz validator, light surface #fcfcfb):
factor-rank #2a78d6, momentum #eb6834, always-bullish #1baf7a. The aqua slot is
below 3:1 contrast, so every bar carries a visible value label.
"""
import json
import os
from collections import defaultdict

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
CMP = os.path.dirname(HERE)
RES = os.path.join(CMP, "backtest_data", "results")
LEDGER = os.path.join(os.path.dirname(CMP), "signals", "ledger.jsonl")

SURF, INK, INK2, MUTED, GRID, AXIS = "#fcfcfb", "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c3c2b7"
C = {"factor-rank": "#2a78d6", "baseline-momentum": "#eb6834", "baseline-bullish": "#1baf7a"}
plt.rcParams.update({
    "font.family": ["Microsoft YaHei", "SimHei", "DejaVu Sans"], "axes.unicode_minus": False,
    "figure.facecolor": SURF, "axes.facecolor": SURF, "axes.edgecolor": AXIS, "axes.labelcolor": INK2,
    "xtick.color": MUTED, "ytick.color": MUTED, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6,
    "axes.spines.top": False, "axes.spines.right": False, "font.size": 10,
})

T = {
    "zh": {
        "fr": "多因子排名", "mom": "一个月动量（基准）", "bull": "永远偏多（基准）",
        "f1t": "命中率：排名并不比“永远偏多”更好", "f1y": "命中数 ÷ 计分数",
        "f1s": "回测，每 20 个交易日调仓，之后 20 个交易日相对 SPY；柱上为命中数／计分数",
        "uB": "34 只大盘科技股\n2012-01 至 2026-10", "uA": "7 只覆盖股（至少 5 只有数据）\n2012-01 至 2026-10",
        "f2t": "区分能力：偏多组减偏空组的超额收益，逐期累加", "f2y": "累计差（百分点，简单相加）",
        "f2s": "34 只大盘科技股，回测。线越往上，说明“看多的”比“看空的”跑得越好；接近水平说明没有区分能力",
        "f3t": "多因子排名逐年区分能力（34 只大盘科技股）", "f3y": "当年各期平均差（百分点）",
        "f3s": "偏多组平均超额收益减偏空组；标 * 的年份 |t| > 2。15 年中 7 年为正",
        "f4t": "第 1 轮各方法结论（参考 2026-11-27 收盘，2026-12-28 后结算）",
        "f4s": "相对 SPY，20 个交易日。模型观点、未经验证、非投资建议",
        "m": {"stock-signal/four-factor": "四因子\n(stock-signal)", "stock-playbook/dcf": "规则化 DCF",
              "stock-playbook/factor-rank": "多因子排名", "stock-playbook/baseline-momentum": "动量基准",
              "stock-playbook/baseline-bullish": "永远偏多基准"},
        "r": {"bullish": "偏多", "neutral": "中性", "bearish": "偏空", "none": "未出结论"},
        "lab": "回测结果，不是预测",
    },
    "en": {
        "fr": "Factor rank", "mom": "1-month momentum (baseline)", "bull": "Always bullish (baseline)",
        "f1t": "Hit rate: the ranking does no better than 'always bullish'", "f1y": "Hits ÷ scored calls",
        "f1s": "Backtest, rebalanced every 20 trading days, next 20 trading days vs SPY; bars show hits / scored",
        "uB": "34 large-cap tech names\n2012-01 to 2026-10", "uA": "7 covered names (5+ with data)\n2012-01 to 2026-10",
        "f2t": "Separation: bullish minus bearish excess return, summed over rebalances", "f2y": "Cumulative spread (pp, simple sum)",
        "f2s": "34 large-cap tech names, backtest. Rising = bullish picks beat bearish ones; flat = no separation",
        "f3t": "Factor-rank separation by year (34 large-cap tech names)", "f3y": "Mean spread per rebalance (pp)",
        "f3s": "Bullish minus bearish mean excess return; * marks |t| > 2. Positive in 7 of 15 years",
        "f4t": "Round 1 readings by method (closes of 2026-11-27, settles after 2026-12-28)",
        "f4s": "Versus SPY, 20 trading days. Model views, unvalidated, not investment advice",
        "m": {"stock-signal/four-factor": "Four-factor\n(stock-signal)", "stock-playbook/dcf": "Rule-based DCF",
              "stock-playbook/factor-rank": "Factor rank", "stock-playbook/baseline-momentum": "Momentum\nbaseline",
              "stock-playbook/baseline-bullish": "Always-bullish\nbaseline"},
        "r": {"bullish": "Bullish", "neutral": "Neutral", "bearish": "Bearish", "none": "No reading"},
        "lab": "Backtest result, not a forecast",
    },
}


def load(name):
    with open(os.path.join(RES, name), encoding="utf-8") as f:
        return json.load(f)


def per_date_spreads(res, method):
    out = []
    for r in res["rebalances"]:
        calls = (r.get("calls") or {}).get(method) or []
        b = [c["excess"] for c in calls if c.get("reading") == "bullish" and c.get("excess") is not None]
        s = [c["excess"] for c in calls if c.get("reading") == "bearish" and c.get("excess") is not None]
        if b and s:
            out.append((r["date"], sum(b) / len(b) - sum(s) / len(s)))
    return out


def summary(res):
    return {s["method"]: s for s in res["summary"]}


def footer(fig, text):
    fig.text(0.01, 0.01, text, color=MUTED, fontsize=8, ha="left", va="bottom")


def fig1(lang, B, A, data):
    t = T[lang]
    fig, ax = plt.subplots(figsize=(9, 4.8))
    groups = [(t["uB"], summary(B)), (t["uA"], summary(A))]
    methods = [("factor-rank", t["fr"]), ("baseline-momentum", t["mom"]), ("baseline-bullish", t["bull"])]
    w = 0.26
    rows = []
    for gi, (gname, sm) in enumerate(groups):
        for mi, (m, mname) in enumerate(methods):
            s = sm[m]
            rate = s["hits"] / s["scored"]
            x = gi + (mi - 1) * (w + 0.02)
            ax.bar(x, rate, w, color=C[m], label=mname if gi == 0 else None, zorder=3)
            ax.text(x, rate + 0.008, f"{rate:.1%}\n{s['hits']}/{s['scored']}", ha="center", va="bottom", fontsize=8, color=INK)
            rows.append({"universe": gname.split("\n")[0], "method": m, "hits": s["hits"], "scored": s["scored"], "rate": round(rate, 4)})
    ax.axhline(0.5, color=AXIS, linewidth=1, zorder=2)
    ax.set_xticks([0, 1], [g[0] for g in groups])
    ax.set_ylim(0.3, 0.66)
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
    ax.set_ylabel(t["f1y"])
    ax.set_title(t["f1t"], loc="left", color=INK, fontsize=12, pad=26)
    ax.text(0, 1.02, t["f1s"], transform=ax.transAxes, color=INK2, fontsize=8.5)
    ax.legend(frameon=False, loc="upper right", fontsize=8.5, ncol=3, bbox_to_anchor=(1, 0.995))
    ax.grid(axis="x", visible=False)
    footer(fig, t["lab"])
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(os.path.join(HERE, f"fig1_hit_rate_{lang}.png"), dpi=160)
    plt.close(fig)
    data["fig1"] = rows


def fig2(lang, B, data):
    t = T[lang]
    fig, ax = plt.subplots(figsize=(9, 4.6))
    out = {}
    for m, name in (("factor-rank", t["fr"]), ("baseline-momentum", t["mom"])):
        sp = per_date_spreads(B, m)
        xs = [matplotlib.dates.datestr2num(d) for d, _ in sp]
        cum, ys = 0.0, []
        for _, v in sp:
            cum += v * 100
            ys.append(cum)
        ax.plot(xs, ys, color=C[m], linewidth=2, zorder=3)
        ax.text(xs[-1], ys[-1], f"  {name}\n  {ys[-1]:+.1f}pp", color=INK, fontsize=8.5, va="center")
        out[m] = {"n_dates": len(sp), "final_cum_pp": round(ys[-1], 2), "mean_pp": round(sum(v for _, v in sp) / len(sp) * 100, 3)}
    ax.axhline(0, color=AXIS, linewidth=1, zorder=2)
    ax.xaxis_date()
    ax.set_ylabel(t["f2y"])
    ax.set_title(t["f2t"], loc="left", color=INK, fontsize=12, pad=26)
    ax.text(0, 1.02, t["f2s"], transform=ax.transAxes, color=INK2, fontsize=8.5)
    ax.margins(x=0.02)
    ax.set_xlim(right=ax.get_xlim()[1] + 900)
    footer(fig, t["lab"])
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(os.path.join(HERE, f"fig2_cumulative_spread_{lang}.png"), dpi=160)
    plt.close(fig)
    data["fig2"] = out


def fig3(lang, B, data):
    t = T[lang]
    yrs = B["by_year"]["factor-rank"]
    fig, ax = plt.subplots(figsize=(9, 4.4))
    rows = []
    for y in yrs:
        v = (y["mean_spread"] or 0) * 100
        ax.bar(y["year"], v, 0.7, color=C["factor-rank"], zorder=3)
        star = "*" if y["t_stat"] is not None and abs(y["t_stat"]) > 2 else ""
        ax.text(y["year"], v + (0.08 if v >= 0 else -0.08), f"{v:+.1f}{star}", ha="center",
                va="bottom" if v >= 0 else "top", fontsize=8, color=INK)
        rows.append({"year": y["year"], "mean_spread_pp": round(v, 3), "t": y["t_stat"], "dates": y["spread_dates"]})
    ax.axhline(0, color=AXIS, linewidth=1, zorder=2)
    ax.set_xticks([y["year"] for y in yrs], [str(y["year"]) for y in yrs], rotation=0, fontsize=8)
    ax.set_ylabel(t["f3y"])
    ax.set_title(t["f3t"], loc="left", color=INK, fontsize=12, pad=26)
    ax.text(0, 1.02, t["f3s"], transform=ax.transAxes, color=INK2, fontsize=8.5)
    ax.grid(axis="x", visible=False)
    lo, hi = ax.get_ylim()
    ax.set_ylim(lo - 0.4, hi + 0.4)
    footer(fig, t["lab"])
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(os.path.join(HERE, f"fig3_by_year_{lang}.png"), dpi=160)
    plt.close(fig)
    data["fig3"] = rows


def fig4(lang, data):
    t = T[lang]
    order = ["stock-signal/four-factor", "stock-playbook/dcf", "stock-playbook/factor-rank",
             "stock-playbook/baseline-momentum", "stock-playbook/baseline-bullish"]
    tickers = ["NVDA", "AMD", "MU", "AVGO", "SNDK", "NBIS", "GOOGL"]
    grid = defaultdict(dict)
    with open(LEDGER, encoding="utf-8-sig") as f:
        for line in f:
            if not line.strip():
                continue
            e = json.loads(line)
            if e.get("ref_date") != "2026-11-27":
                continue
            key = f'{e.get("source_skill", "stock-signal")}/{e.get("module", "four-factor")}'
            lab = e["summary"]["label"]
            r = {"Leaning bullish": "bullish", "Leaning bearish": "bearish", "Neutral": "neutral",
                 "Split": "neutral"}.get(lab, "none")
            grid[key][e["ticker"]] = r
    fill = {"bullish": "#2a78d6", "bearish": "#eb6834", "neutral": "#f0efec", "none": SURF}
    txt = {"bullish": "#ffffff", "bearish": "#ffffff", "neutral": INK, "none": MUTED}
    fig, ax = plt.subplots(figsize=(9.5, 4.2))
    for i, m in enumerate(order):
        for j, tk in enumerate(tickers):
            r = grid[m].get(tk, "none")
            ax.add_patch(plt.Rectangle((j + 0.04, len(order) - 1 - i + 0.06), 0.92, 0.88, facecolor=fill[r],
                                       edgecolor=AXIS if r == "none" else SURF, linewidth=1 if r == "none" else 2,
                                       hatch="//" if r == "none" else None))
            ax.text(j + 0.5, len(order) - 1 - i + 0.5, t["r"][r], ha="center", va="center", fontsize=9, color=txt[r])
    ax.set_xlim(0, len(tickers))
    ax.set_ylim(0, len(order))
    ax.set_xticks([j + 0.5 for j in range(len(tickers))], tickers)
    ax.set_yticks([len(order) - 1 - i + 0.5 for i in range(len(order))], [t["m"][m] for m in order], fontsize=9)
    ax.tick_params(length=0)
    ax.xaxis.tick_top()
    ax.grid(False)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_title(t["f4t"], loc="left", color=INK, fontsize=12, pad=30)
    footer(fig, t["f4s"])
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(os.path.join(HERE, f"fig4_round1_{lang}.png"), dpi=160)
    plt.close(fig)
    data["fig4"] = {m: grid[m] for m in order}


def main():
    B, A = load("B_default.json"), load("A_min5.json")
    data = {}
    for lang in ("zh", "en"):
        fig1(lang, B, A, data)
        fig2(lang, B, data)
        fig3(lang, B, data)
        fig4(lang, data)
    with open(os.path.join(HERE, "chart_data.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(json.dumps(data, ensure_ascii=False, indent=1)[:3000])


if __name__ == "__main__":
    main()
