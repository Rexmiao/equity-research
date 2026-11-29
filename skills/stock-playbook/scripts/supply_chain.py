#!/usr/bin/env python3
"""Map a company's supply-chain and customer relationships by country and score the
geopolitical exposure (stock-playbook play 9: supply-chain).

Usage:
    python supply_chain.py network.json
    python supply_chain.py network.json --out-json result.json --out-md tables.md --chart exposure.png
    python supply_chain.py network.json --scenario TW --scenario CN --strict

Input (UTF-8 JSON, with or without a BOM):
{
  "company": {"name": "Advanced Micro Devices", "ticker": "AMD", "as_of": "2026-11-29"},
  "sources": [
    {"id": "S1", "document": "AMD 10-K FY2025", "label": "Reported", "period": "FY ended 2025-12-27",
     "url": "https://www.sec.gov/...", "retrieved": "2026-11-29"}      # id, label, document REQUIRED
  ],
  "level_weights": {"high": 1.0, "medium": 0.5, "low": 0.2},          # optional; these are the defaults
  "totals": {"revenue_region": {"value": 34639, "unit": "USD m", "source": "S1"}},  # needed for "amount"
  "edges": [
    {"counterparty": "TSMC", "role": "foundry", "countries": ["TW"], "level": "high",
     "sole_source": true, "source": "S1", "evidence": "all wafers for CPU/GPU at 7 nm or smaller"},
    {"counterparty": "GLOBALFOUNDRIES", "role": "foundry", "countries": ["US", "DE", "SG"],
     "level": "medium", "source": ["S1", "S2"]},
    {"counterparty": "Customers billed in Taiwan", "role": "revenue_region", "countries": ["TW"],
     "amount": 5186, "source": "S1"}
  ],
  "country_risk": {
    "label": "Assumption",                     # REQUIRED: "Assumption" or "Third-party"
    "source": "analyst assumption informed by S1 risk factors",   # REQUIRED
    # Third-party only: also "outlet" and "date", or "source_id" naming a source with url and retrieved
    "dimensions": ["conflict", "sanctions_export_control", "policy"],
    "dimension_weights": {"conflict": 1, "sanctions_export_control": 1, "policy": 1},  # optional, default equal
    "rows": [{"country": "TW", "name": "Taiwan", "scores": {"conflict": 4, "sanctions_export_control": 3,
              "policy": 2}, "rationale": "..."}]
  },
  "scenarios": ["TW", "CN"],                   # optional; default = every located country (not buckets)
  "high_risk_threshold": 4.0,                  # optional
  "elevated_threshold": 2.5                    # optional; must be below high_risk_threshold
}

Edge fields:
  role        supplier | foundry | assembly | raw_material | customer | revenue_region
              (supply side: the first four; demand side: customer, revenue_region)
  countries   facility (or billing) countries, ISO-like codes. Use "UNDISCLOSED" when the
              filing does not say, and "OTHER" for a reported residual bucket ("Other regions").
              "UNMAPPED" is reserved for the script.
  exactly one of
     share    disclosed dependency share, 0 < share <= 1 (fraction of the role's supply or revenue)
     amount   disclosed amount; share = amount / totals[role].value (Calculation)
     level    qualitative dependency: a key of level_weights (Assumption weight)
  country_split  optional {country: fraction} summing to 1 over `countries` (renormalised; countries
              with fraction 0 are dropped); without it the edge is split equally (flagged Assumption).
              "split_label" says where the split comes from.
  sole_source optional JSON boolean (sole or single source as stated in the source)
  source      REQUIRED: a source id or list of ids present in "sources". Edges without a valid
              source are REJECTED (listed, never counted).
  label       optional; must be a known label and may not be stronger than the cited sources.
              Any Third-party source makes the edge Third-party.
  One edge per (counterparty, role): a repeated pair is rejected, not added.

Rules and formulas (per role, because stages such as foundry and assembly are not additive):
  weight w_e   = share, or amount / total, or level_weights[level]
  allocation   a_e,c = country_split[c] or 1 / len(countries)
  remainder    R = 1 - sum of disclosed shares, only when every edge of the role is disclosed
               (share/amount) and they cover less than the whole; R is an UNMAPPED bucket, so the
               shares become fractions of the role total. Otherwise R = 0.
  exposure     E_c = sum_e w_e * a_e,c ;  W = sum_e w_e + R ;  s_c = E_c / W  (share of mapped weight)
  disclosed_c  = sum over disclosed-share edges of share * a_e,c (fraction of the role's total)
  HHI_country  = sum_c s_c^2. Buckets OTHER/UNDISCLOSED/UNKNOWN/UNMAPPED are not countries, so two
               values: upper = each bucket counted as one country; lower = buckets fully fragmented (0).
  HHI_counterparty = sum_k (sum_{e of k} w_e / W)^2, upper with R as one entity, lower without it;
               effective number = 1 / HHI upper. Not computed for revenue_region (regions are not
               counterparties).
  composite risk r_c = weighted mean of dimension scores (1-5); band high if r_c >= high_risk_threshold,
               elevated if r_c >= elevated_threshold, else low
  risk-weighted score = sum_scored s_c r_c / sum_scored s_c ; unscored share reported separately
  high-risk share = sum of s_c where r_c >= high_risk_threshold
  scenario X   allocated = E_X / W
               upper bound (located) = sum of w_e of edges with any facility in X / W
               upper bound incl. buckets = located + edges not in X that have an UNDISCLOSED/UNKNOWN
                   facility, or an OTHER facility when X is not itself listed in the role, + R, all / W
               (both bounds treat an edge as fully lost if any of its facilities may be in X)

--strict exits 3, and writes no --out-* or --chart files, when any edge was rejected, an edge cites
only Assumption/Calculation sources, a role mixes disclosed shares with level weights, or no edge
was accepted. The JSON still goes to stdout so the problems can be read ("strict_issues").

Outputs: JSON on stdout (inputs echoed with labels, per-role tables, scenarios, rejected edges,
warnings, a Mermaid "graph LR" diagram grouped by country). --out-md writes the tables and the
diagram as Markdown. --chart writes a PNG bar chart only if matplotlib imports.

Standard library only (matplotlib optional). Deterministic. It never invents relationships,
shares or scores: everything comes from the input file.
"""
import argparse
import json
import math
import sys

SUPPLY_ROLES = ("supplier", "foundry", "assembly", "raw_material")
DEMAND_ROLES = ("customer", "revenue_region")
ROLES = SUPPLY_ROLES + DEMAND_ROLES
BUCKETS = {"OTHER", "UNDISCLOSED", "UNKNOWN", "UNMAPPED"}
OPEN_BUCKETS = {"UNDISCLOSED", "UNKNOWN"}   # may hide any country
RESERVED = {"UNMAPPED"}
DEFAULT_LEVELS = {"high": 1.0, "medium": 0.5, "low": 0.2}
RISK_LABELS = {"Assumption", "Third-party"}
SOURCE_LABELS = {"Reported", "Guidance", "Market data", "Third-party", "Calculation", "Assumption"}
LABEL_RANK = {"Reported": 3, "Guidance": 3, "Market data": 3, "Calculation": 2, "Third-party": 1, "Assumption": 0}
WEAK_LABELS = {"Assumption", "Calculation"}
TOL = 1e-6


class InputError(ValueError):
    pass


def _r(x, n=4):
    return None if x is None else round(x + 0.0, n)


def _is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _norm_country(c):
    if not isinstance(c, str) or not c.strip():
        raise InputError("country codes must be non-empty strings")
    return c.strip().upper()


def _nonempty(x):
    return isinstance(x, str) and bool(x.strip())


# ----------------------------------------------------------------------------- validation

def validate_risk(cr, sources):
    if not isinstance(cr, dict):
        raise InputError("country_risk is required: an object with label, source, dimensions and rows")
    label = cr.get("label")
    if label not in RISK_LABELS:
        raise InputError('country_risk.label must be "Assumption" or "Third-party" (got %r): '
                         "country-risk scores are never Reported facts" % (label,))
    if not _nonempty(cr.get("source")):
        raise InputError("country_risk.source is required (who set the scores, or which third party and date)")
    if label == "Third-party":
        sid = cr.get("source_id")
        ok_outlet = _nonempty(cr.get("outlet")) and _nonempty(cr.get("date"))
        ok_sid = isinstance(sid, str) and sid in sources and sources[sid].get("url") and sources[sid].get("retrieved")
        if not (ok_outlet or ok_sid):
            raise InputError("a Third-party country_risk needs outlet and date, or source_id naming a "
                             "listed source with url and retrieved")
    dims = cr.get("dimensions")
    if not isinstance(dims, list) or not dims or not all(_nonempty(d) for d in dims):
        raise InputError("country_risk.dimensions must be a non-empty list of names")
    if len(set(dims)) != len(dims):
        raise InputError("country_risk.dimensions has duplicates")
    dw = cr.get("dimension_weights")
    if dw is None:
        dw = {d: 1.0 for d in dims}
    elif not isinstance(dw, dict):
        raise InputError("country_risk.dimension_weights must be an object {dimension: weight}")
    for d in dims:
        if not _is_num(dw.get(d)) or dw[d] < 0:
            raise InputError("dimension_weights[%r] must be a non-negative number" % d)
    extra = set(dw) - set(dims)
    if extra:
        raise InputError("dimension_weights has unknown dimensions: %s" % sorted(extra))
    if sum(dw[d] for d in dims) <= 0:
        raise InputError("dimension_weights must not all be zero")
    rows = cr.get("rows")
    if not isinstance(rows, list):
        raise InputError("country_risk.rows must be a list")
    table = {}
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            raise InputError("country_risk.rows[%d] must be an object" % i)
        c = _norm_country(row.get("country"))
        if c in BUCKETS:
            raise InputError("country_risk.rows[%d]: %s is a bucket, not a country" % (i, c))
        if c in table:
            raise InputError("country_risk.rows has %s twice" % c)
        sc = row.get("scores")
        if not isinstance(sc, dict):
            raise InputError("country_risk.rows[%d].scores must be an object" % i)
        unknown = set(sc) - set(dims)
        if unknown:
            raise InputError("country_risk.rows[%d] (%s) has unknown dimensions %s" % (i, c, sorted(unknown)))
        for d in dims:
            v = sc.get(d)
            if not _is_num(v) or not 1 <= v <= 5:
                raise InputError("score %s/%s must be a number from 1 to 5 (got %r)" % (c, d, v))
        comp = sum(sc[d] * dw[d] for d in dims) / sum(dw[d] for d in dims)
        table[c] = {"country": c, "name": row.get("name") or c, "scores": {d: sc[d] for d in dims},
                    "composite": comp, "rationale": row.get("rationale")}
    out = {"label": label, "source": cr["source"], "dimensions": dims,
           "dimension_weights": {d: dw[d] for d in dims}, "table": table}
    for k in ("outlet", "date", "source_id"):
        if cr.get(k) is not None:
            out[k] = cr[k]
    return out


def _edge_label(i, name, explicit, labels, warnings):
    if "Third-party" in labels:
        inherited = "Third-party"
    elif "Reported" in labels:
        inherited = "Reported"
    else:
        inherited = max(labels, key=lambda l: (LABEL_RANK[l], l))
    if explicit is None or explicit == inherited:
        return inherited
    if "Third-party" in labels and explicit != "Assumption":
        warnings.append("edge %s (%s) cites a Third-party source; labelled Third-party (not %s)" % (i, name, explicit))
        return "Third-party"
    if explicit in labels or LABEL_RANK[explicit] < LABEL_RANK[inherited]:
        return explicit
    warnings.append("edge %s (%s): label %s is stronger than its cited sources (%s); labelled %s"
                    % (i, name, explicit, ", ".join(sorted(labels)), inherited))
    return inherited


def validate(data):
    if not isinstance(data, dict):
        raise InputError("input must be a JSON object")
    warnings = []
    comp = data.get("company")
    if not isinstance(comp, dict) or not comp.get("name"):
        raise InputError("company.name is required")
    srcs = data.get("sources")
    if not isinstance(srcs, list):
        raise InputError("sources must be a list of {id, document, label, url, retrieved, ...}")
    sources = {}
    for s in srcs:
        sid = s.get("id") if isinstance(s, dict) else None
        if not _nonempty(sid):
            raise InputError("every source needs an id")
        if sid in sources:
            raise InputError("duplicate source id %s" % sid)
        if s.get("label") not in SOURCE_LABELS:
            raise InputError("source %s label must be one of %s" % (sid, sorted(SOURCE_LABELS)))
        if not _nonempty(s.get("document")):
            raise InputError("source %s needs a non-empty document (what was read)" % sid)
        miss = [k for k in ("url", "retrieved") if not s.get(k)]
        if miss:
            warnings.append("source %s has no %s (common.md §2 wants both in the source table)" % (sid, " or ".join(miss)))
        sources[sid] = s
    levels = data.get("level_weights")
    if levels is None:
        levels = dict(DEFAULT_LEVELS)
    if not isinstance(levels, dict) or not levels:
        raise InputError("level_weights must be an object {level: positive weight}")
    for k, v in levels.items():
        if not _is_num(v) or v <= 0:
            raise InputError("level_weights[%r] must be a positive number" % k)
    totals_in = data.get("totals") or {}
    if not isinstance(totals_in, dict):
        raise InputError("totals must be an object {role: {value, unit, source}}")
    totals = {}
    for role, t in totals_in.items():
        if role not in ROLES:
            raise InputError("totals has unknown role %r" % role)
        if not isinstance(t, dict) or not _is_num(t.get("value")) or t["value"] <= 0:
            raise InputError("totals[%s].value must be a positive number" % role)
        if not isinstance(t.get("source"), str) or t["source"] not in sources:
            raise InputError("totals[%s].source must be a listed source id" % role)
        totals[role] = t
    risk = validate_risk(data.get("country_risk"), sources)
    thr = data.get("high_risk_threshold", 4.0)
    if not _is_num(thr) or not 1 <= thr <= 5:
        raise InputError("high_risk_threshold must be between 1 and 5")
    elev = data.get("elevated_threshold", 2.5)
    if not _is_num(elev) or not 1 <= elev < thr:
        raise InputError("elevated_threshold must be a number from 1 to below high_risk_threshold (%s)" % thr)
    edges_in = data.get("edges")
    if not isinstance(edges_in, list):
        raise InputError("edges must be a list")

    edges, rejected, weak = [], [], []
    seen = set()
    for i, e in enumerate(edges_in):
        if not isinstance(e, dict):
            rejected.append({"index": i, "counterparty": None, "reasons": ["edge is not an object"]})
            continue
        name = e.get("counterparty")
        reasons = []
        if not _nonempty(name):
            reasons.append("counterparty name missing")
        role = e.get("role")
        if not isinstance(role, str) or role not in ROLES:
            reasons.append("role must be one of %s (got %r)" % (", ".join(ROLES), role))
        src = e.get("source")
        if isinstance(src, str):
            src_ids = [src] if src else []
        elif isinstance(src, list):
            src_ids = src
        else:
            src_ids = []
        if not src_ids:
            reasons.append("no source id: every relationship needs a citation")
        elif not all(_nonempty(s) for s in src_ids):
            reasons.append("source ids must be non-empty strings (got %r)" % (src_ids,))
        else:
            missing = [s for s in src_ids if s not in sources]
            if missing:
                reasons.append("source id(s) not in sources: %s" % ", ".join(missing))
        countries = e.get("countries")
        clist = []
        if not isinstance(countries, list) or not countries:
            reasons.append('countries must be a non-empty list (use "UNDISCLOSED" if the filing does not say)')
        else:
            try:
                clist = [_norm_country(c) for c in countries]
            except InputError as ex:
                reasons.append(str(ex))
                clist = []
            if len(set(clist)) != len(clist):
                reasons.append("countries has duplicates")
            if RESERVED & set(clist):
                reasons.append("UNMAPPED is reserved for the script's remainder bucket")
        qty = [k for k in ("share", "amount", "level") if e.get(k) is not None]
        weight, basis, disclosed = None, None, None
        if len(qty) != 1:
            reasons.append("give exactly one of share, amount or level (got %s)" % (qty or "none"))
        elif qty[0] == "share":
            v = e["share"]
            if not _is_num(v) or not 0 < v <= 1:
                reasons.append("share must be a fraction in (0, 1] (got %r)" % (v,))
            else:
                weight, basis, disclosed = float(v), "disclosed share", float(v)
        elif qty[0] == "amount":
            v = e["amount"]
            if role not in totals:
                reasons.append("amount needs totals[%s] to turn it into a share" % role)
            elif not _is_num(v) or v <= 0:
                reasons.append("amount must be a positive number")
            elif v > totals[role]["value"] * (1 + TOL):
                reasons.append("amount exceeds totals[%s]" % role)
            else:
                weight = v / totals[role]["value"]
                basis, disclosed = "disclosed amount / total (Calculation)", weight
        else:
            lv = e["level"]
            if not isinstance(lv, str) or lv not in levels:
                reasons.append("level must be one of %s (got %r)" % (sorted(levels), lv))
            else:
                weight, basis = float(levels[lv]), "level %s (Assumption weight)" % lv
        if "sole_source" in e and not isinstance(e["sole_source"], bool):
            reasons.append("sole_source must be true or false (got %r)" % (e["sole_source"],))
        explicit = e.get("label")
        if explicit is not None and explicit not in SOURCE_LABELS:
            reasons.append("label must be one of %s (got %r)" % (sorted(SOURCE_LABELS), explicit))
        split, split_basis = None, None
        if clist and not reasons:
            cs = e.get("country_split")
            if cs is None:
                split = {c: 1.0 / len(clist) for c in clist}
                split_basis = "equal split (Assumption)" if len(clist) > 1 else "single country"
            else:
                try:
                    cs2 = {_norm_country(k): v for k, v in cs.items()}
                except (InputError, AttributeError):
                    cs2 = None
                if not cs2 or set(cs2) != set(clist) or not all(_is_num(v) and v >= 0 for v in cs2.values()) \
                        or abs(sum(cs2.values()) - 1) > 1e-3:
                    reasons.append("country_split must cover exactly the listed countries with fractions summing to 1")
                else:
                    tot = sum(cs2.values())
                    split = {c: float(cs2[c]) / tot for c in clist if cs2[c] > 0}
                    split_basis = "country_split (%s)" % e.get("split_label", "as given")
        if not reasons:
            key = (name.strip().casefold(), role)
            if key in seen:
                reasons.append("duplicate edge for (%s, %s): give one edge per counterparty and role" % (name.strip(), role))
        if reasons:
            rejected.append({"index": i, "counterparty": name, "role": role, "reasons": reasons})
            continue
        seen.add(key)
        labels = {sources[s]["label"] for s in src_ids}
        label = _edge_label(i, name, explicit, labels, warnings)
        if labels <= WEAK_LABELS:
            weak.append(name.strip())
            warnings.append("edge %s (%s) cites only %s sources: not a documented relationship"
                            % (i, name, "/".join(sorted(labels))))
        edges.append({"index": i, "counterparty": name.strip(), "role": role, "side":
                      "supply" if role in SUPPLY_ROLES else "demand", "countries": clist, "split": split,
                      "split_basis": split_basis, "weight": weight, "basis": basis, "disclosed": disclosed,
                      "sole_source": e.get("sole_source") is True, "sources": list(src_ids), "label": label,
                      "evidence": e.get("evidence"), "note": e.get("note")})
    scen = data.get("scenarios")
    if scen is not None:
        if not isinstance(scen, list):
            raise InputError("scenarios must be a list of country codes")
        scen = list(dict.fromkeys(_norm_country(c) for c in scen))
    return {"company": comp, "sources": sources, "levels": levels, "totals": totals, "risk": risk,
            "threshold": float(thr), "elevated": float(elev), "edges": edges, "rejected": rejected,
            "warnings": warnings, "weak": weak, "scenarios": scen}


# ----------------------------------------------------------------------------- analysis

def band(comp, thr, elev=2.5):
    if comp is None:
        return "unscored"
    if comp >= thr:
        return "high"
    if comp >= elev:
        return "elevated"
    return "low"


def hhi(shares):
    return sum(s * s for s in shares)


def role_remainder(edges):
    """UNMAPPED remainder: only for roles where every edge is a disclosed share/amount."""
    if any(e["disclosed"] is None for e in edges):
        return 0.0
    cov = sum(e["disclosed"] for e in edges)
    return 1.0 - cov if cov < 1 - 1e-3 else 0.0


def analyse_role(role, edges, risk, thr, elev):
    R = role_remainder(edges)
    W = sum(e["weight"] for e in edges) + R
    exp, disc, n_edges = {}, {}, {}
    for e in edges:
        for c, a in e["split"].items():
            exp[c] = exp.get(c, 0.0) + e["weight"] * a
            n_edges[c] = n_edges.get(c, 0) + 1
            if e["disclosed"] is not None:
                disc[c] = disc.get(c, 0.0) + e["disclosed"] * a
    if R > 0:
        exp["UNMAPPED"] = R
        n_edges["UNMAPPED"] = 0
    table = risk["table"]
    rows = []
    for c in sorted(exp, key=lambda k: (-exp[k], k)):
        r = table.get(c)
        comp = None if (r is None or c in BUCKETS) else r["composite"]
        rows.append({"country": c, "name": r["name"] if r else c, "weight": _r(exp[c]),
                     "share_of_mapped": _r(exp[c] / W),
                     "disclosed_share": _r(R) if c == "UNMAPPED" else _r(disc.get(c)),
                     "composite_risk": _r(comp, 2), "band": band(comp, thr, elev), "edges": n_edges[c],
                     "bucket": c in BUCKETS})
    shares = {c: exp[c] / W for c in exp}
    h_up = hhi(shares.values())
    h_lo = hhi(v for c, v in shares.items() if c not in BUCKETS)
    by_cp = {}
    for e in edges:
        by_cp[e["counterparty"]] = by_cp.get(e["counterparty"], 0.0) + e["weight"]
    cp_shares = {k: v / W for k, v in by_cp.items()}
    if role == "revenue_region":
        h_cp = h_cp_lo = None
    else:
        h_cp_lo = hhi(cp_shares.values())
        h_cp = h_cp_lo + (R / W) ** 2
    scored = [(shares[c], table[c]["composite"]) for c in shares if c in table and c not in BUCKETS]
    ssum = sum(s for s, _ in scored)
    rw = sum(s * r for s, r in scored) / ssum if ssum > 0 else None
    high = sum(shares[c] for c in shares if c in table and c not in BUCKETS and table[c]["composite"] >= thr)
    bases = {"disclosed" if e["disclosed"] is not None else "qualitative" for e in edges}
    disc_cov = sum(e["disclosed"] for e in edges if e["disclosed"] is not None) if "disclosed" in bases else None
    return {
        "role": role, "side": edges[0]["side"], "edges": len(edges),
        "basis": "mixed" if len(bases) > 1 else next(iter(bases)),
        "total_weight": _r(W), "disclosed_coverage": _r(disc_cov), "unmapped_remainder": _r(R),
        "countries": rows,
        "hhi_country_upper": _r(h_up), "hhi_country_lower": _r(h_lo),
        "effective_countries": _r(1 / h_up if h_up else None, 2),
        "hhi_counterparty": _r(h_cp), "hhi_counterparty_lower": _r(h_cp_lo),
        "effective_counterparties": _r(1 / h_cp if h_cp else None, 2),
        "counterparties": [{"counterparty": k, "share_of_mapped": _r(cp_shares[k])}
                           for k in sorted(cp_shares, key=lambda k: (-cp_shares[k], k))],
        "risk_weighted_score": _r(rw, 2), "unscored_share": _r(1 - ssum),
        "high_risk_share": _r(high),
        "sole_source": [e["counterparty"] for e in edges if e["sole_source"]],
    }


def scenario(country, by_role):
    out = {"country": country, "roles": []}
    for role, edges in by_role.items():
        R = role_remainder(edges)
        W = sum(e["weight"] for e in edges) + R
        located = {c for e in edges for c in e["split"]}
        hit = [e for e in edges if country in e["split"]]

        def may_hide(e):
            return any(c in OPEN_BUCKETS or (c == "OTHER" and country not in located) for c in e["split"])
        unlocated = [e for e in edges if country not in e["split"] and may_hide(e)]
        bucket_w = sum(e["weight"] for e in unlocated) + R
        if not hit and bucket_w <= 0:
            continue
        alloc = sum(e["weight"] * e["split"][country] for e in hit)
        upper = sum(e["weight"] for e in hit)
        disc = [e for e in hit if e["disclosed"] is not None]
        out["roles"].append({
            "role": role, "side": edges[0]["side"],
            "affected": [{"counterparty": e["counterparty"], "allocation_to_country": _r(e["split"][country]),
                          "edge_share_of_mapped": _r(e["weight"] / W), "basis": e["basis"],
                          "sole_source": e["sole_source"], "sources": e["sources"]} for e in hit],
            "allocated_share_of_mapped": _r(alloc / W),
            "upper_bound_located": _r(upper / W),
            "upper_bound_incl_buckets": _r((upper + bucket_w) / W),
            "unlocated_could_be_here": [e["counterparty"] for e in unlocated] + (["UNMAPPED remainder"] if R > 0 else []),
            "disclosed_share_affected": _r(sum(e["disclosed"] * e["split"][country] for e in disc)) if disc else None,
            "sole_source_affected": [e["counterparty"] for e in hit if e["sole_source"]],
        })
    return out


def _mlabel(s):
    return str(s).replace('"', "#quot;").replace("<", "").replace(">", "").replace("|", "/")


def mermaid(company, edges, risk, thr, elev):
    co = company.get("ticker") or company["name"]
    lines = ["graph LR", '  CO(["%s"])' % _mlabel(co)]
    cidx = {c: k for k, c in enumerate(sorted({c for e in edges for c in e["split"]}))}
    nodes_by_country, links, cls = {}, [], {}
    for e in edges:
        for c, a in e["split"].items():
            nid = "e%d_c%d" % (e["index"], cidx[c])
            q = ("%.1f%%" % (e["disclosed"] * 100)) if e["disclosed"] is not None else e["basis"].split(" (")[0].replace("level ", "")
            lab = "%s<br/>%s, %s%s" % (_mlabel(e["counterparty"]), e["role"], q, ", SOLE" if e["sole_source"] else "")
            if len(e["split"]) > 1:
                lab += "<br/>split %.2f" % a
            if e["label"] == "Third-party":
                lab += "<br/>Third-party"
            nodes_by_country.setdefault(c, []).append('    %s["%s"]' % (nid, lab))
            r = risk["table"].get(c)
            cls[nid] = band(None if (r is None or c in BUCKETS) else r["composite"], thr, elev)
            links.append("  %s --> CO" % nid if e["side"] == "supply" else "  CO --> %s" % nid)
    for c in sorted(nodes_by_country):
        r = risk["table"].get(c)
        title = "%s (%s)" % (r["name"], c) if r else c
        if r and c not in BUCKETS:
            title += ", risk %.2f" % r["composite"]
        elif c not in BUCKETS:
            title += ", unscored"
        lines.append('  subgraph C%d["%s"]' % (cidx[c], _mlabel(title)))
        lines.extend(nodes_by_country[c])
        lines.append("  end")
    lines.extend(links)
    lines += ["  classDef high fill:#f4c7c3,stroke:#a33,color:#000",
              "  classDef elevated fill:#fde7b0,stroke:#a70,color:#000",
              "  classDef low fill:#d4edda,stroke:#383,color:#000",
              "  classDef unscored fill:#e5e5e5,stroke:#777,color:#000",
              "  classDef company fill:#cfe2ff,stroke:#225,color:#000",
              "  class CO company"]
    for b in ("high", "elevated", "low", "unscored"):
        ids = [k for k in cls if cls[k] == b]
        if ids:
            lines.append("  class %s %s" % (",".join(ids), b))
    return "\n".join(lines)


def analyse(data):
    v = validate(data)
    by_role = {}
    for e in v["edges"]:
        by_role.setdefault(e["role"], []).append(e)
    by_role = {r: by_role[r] for r in ROLES if r in by_role}
    warnings = list(v["warnings"])
    strict = []
    if v["rejected"]:
        strict.append("%d edge(s) rejected (see rejected_edges)" % len(v["rejected"]))
    if v["weak"]:
        strict.append("edges citing only Assumption/Calculation sources: %s" % ", ".join(v["weak"]))
    if not v["edges"]:
        warnings.append("no edge was accepted: the map is empty")
        strict.append("no edge was accepted")
    roles = {r: analyse_role(r, es, v["risk"], v["threshold"], v["elevated"]) for r, es in by_role.items()}
    for r, res in roles.items():
        if res["disclosed_coverage"] is not None and res["disclosed_coverage"] > 1 + 1e-3:
            warnings.append("%s: disclosed shares sum to %.4f > 1; check for double counting" % (r, res["disclosed_coverage"]))
        if res["unmapped_remainder"]:
            warnings.append("%s: disclosed edges cover %.1f%% of the total; the remaining %.1f%% is an UNMAPPED bucket, "
                            "so shares and HHI are fractions of the whole role" % (
                                r, res["disclosed_coverage"] * 100, res["unmapped_remainder"] * 100))
        if res["basis"] == "mixed":
            warnings.append("%s mixes disclosed shares with qualitative level weights; share_of_mapped adds two "
                            "different units and depends on the level weights (Assumption): quote only the "
                            "disclosed_share column" % r)
            strict.append("%s mixes disclosed shares and level weights" % r)
    mapped = sorted({c for e in v["edges"] for c in e["split"]})
    unscored = [c for c in mapped if c not in v["risk"]["table"] and c not in BUCKETS]
    if unscored:
        warnings.append("countries without a risk row (unscored): %s" % ", ".join(unscored))
    eq = [e["counterparty"] for e in v["edges"] if e["split_basis"] == "equal split (Assumption)"]
    if eq:
        warnings.append("equal country split assumed for: %s" % ", ".join(eq))
    scen_list = v["scenarios"] if v["scenarios"] is not None else [c for c in mapped if c not in BUCKETS]
    supply_sole = [e for e in v["edges"] if e["side"] == "supply" and e["sole_source"]]
    tbl = v["risk"]["table"]
    sole_high = [e["counterparty"] for e in supply_sole
                 if any(c in tbl and c not in BUCKETS and tbl[c]["composite"] >= v["threshold"] for c in e["split"])]
    risk_echo = {"label": v["risk"]["label"], "source": v["risk"]["source"],
                 "dimensions": v["risk"]["dimensions"], "dimension_weights": v["risk"]["dimension_weights"],
                 "rows": [{**r, "composite": _r(r["composite"], 2)} for r in
                          sorted(tbl.values(), key=lambda r: r["country"])]}
    for k in ("outlet", "date", "source_id"):
        if k in v["risk"]:
            risk_echo[k] = v["risk"][k]
    return {
        "company": v["company"],
        "assumptions": {
            "level_weights": {"values": v["levels"], "label": "Assumption"},
            "country_risk": risk_echo,
            "high_risk_threshold": v["threshold"],
            "elevated_threshold": v["elevated"],
            "equal_split_edges": eq,
        },
        "edges": [{k: e[k] for k in ("index", "counterparty", "role", "countries", "basis", "sole_source",
                                     "sources", "label", "split_basis", "evidence")} |
                  {"weight": _r(e["weight"]), "split": {c: _r(a) for c, a in e["split"].items()}} for e in v["edges"]],
        "rejected_edges": v["rejected"],
        "sole_source": {"count": len(supply_sole), "counterparties": [e["counterparty"] for e in supply_sole],
                        "in_high_risk_countries": sole_high},
        "by_role": roles,
        "scenarios": [scenario(c, by_role) for c in scen_list],
        "mermaid": mermaid(v["company"], v["edges"], v["risk"], v["threshold"], v["elevated"]),
        "warnings": warnings,
        "strict_issues": strict,
        "sources": [v["sources"][k] for k in sorted(v["sources"], key=lambda s: (len(s), s))],
    }


# ----------------------------------------------------------------------------- output

def _pct(x):
    return "" if x is None else "%.1f%%" % (x * 100)


def _f(x, n=2):
    return "" if x is None else ("%." + str(n) + "f") % x


def to_markdown(res):
    L = ["## Supply-chain exposure: %s" % (res["company"].get("ticker") or res["company"]["name"]), ""]
    for role, r in res["by_role"].items():
        L += ["### %s (%s side, %d edges, basis: %s)" % (role, r["side"], r["edges"], r["basis"]), "",
              "| Country | Share of mapped | Disclosed share | Composite risk | Band | Edges |",
              "| --- | --- | --- | --- | --- | --- |"]
        for c in r["countries"]:
            cname = c["country"] if c["name"] == c["country"] else "%s (%s)" % (c["name"], c["country"])
            L.append("| %s | %s | %s | %s | %s | %d |" % (cname, _pct(c["share_of_mapped"]),
                     _pct(c["disclosed_share"]), _f(c["composite_risk"]), c["band"], c["edges"]))
        L += ["", "| Metric | Value |", "| --- | --- |",
              "| HHI by country (buckets as one / buckets fragmented) | %s / %s |" % (_f(r["hhi_country_upper"], 4), _f(r["hhi_country_lower"], 4)),
              "| Effective number of countries (1/HHI upper) | %s |" % _f(r["effective_countries"])]
        if r["hhi_counterparty"] is None:
            L.append("| HHI by counterparty | n/a (regions are not counterparties) |")
        else:
            L += ["| HHI by counterparty (remainder as one / fragmented) | %s / %s |" % (
                      _f(r["hhi_counterparty"], 4), _f(r["hhi_counterparty_lower"], 4)),
                  "| Effective number of counterparties (1/HHI upper) | %s |" % _f(r["effective_counterparties"])]
        L += ["| Risk-weighted score (scored countries) | %s |" % _f(r["risk_weighted_score"]),
              "| Unscored share (buckets or no risk row) | %s |" % _pct(r["unscored_share"]),
              "| Share in high-risk countries | %s |" % _pct(r["high_risk_share"]),
              "| Disclosed coverage | %s |" % _pct(r["disclosed_coverage"]),
              "| Sole-source counterparties | %s |" % (", ".join(r["sole_source"]) or "none"), ""]
    s = res["sole_source"]
    L += ["**Sole-source supply edges:** %d (%s); in high-risk countries: %s" % (
        s["count"], ", ".join(s["counterparties"]) or "none", ", ".join(s["in_high_risk_countries"]) or "none"), ""]
    L += ["### Scenarios: country disrupted", "",
          "| Country | Role | Affected counterparties | Allocated share | Upper bound (located) | Upper bound incl. buckets | Unlocated that could be here | Disclosed share affected | Sole-source hit |",
          "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for sc in res["scenarios"]:
        for r in sc["roles"]:
            L.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (sc["country"], r["role"],
                     ", ".join(a["counterparty"] for a in r["affected"]) or "none located",
                     _pct(r["allocated_share_of_mapped"]), _pct(r["upper_bound_located"]),
                     _pct(r["upper_bound_incl_buckets"]), ", ".join(r["unlocated_could_be_here"]) or "none",
                     _pct(r["disclosed_share_affected"]), ", ".join(r["sole_source_affected"]) or "none"))
        if not sc["roles"]:
            L.append("| %s | (no mapped relationship) | | | | | | | |" % sc["country"])
    L.append("")
    if res["rejected_edges"]:
        L += ["### Rejected edges (not counted)", "", "| # | Counterparty | Reasons |", "| --- | --- | --- |"]
        for e in res["rejected_edges"]:
            L.append("| %s | %s | %s |" % (e["index"], e.get("counterparty") or "", "; ".join(e["reasons"])))
        L.append("")
    if res["warnings"]:
        L += ["### Warnings", ""] + ["- %s" % w for w in res["warnings"]] + [""]
    L += ["### Network", "", "```mermaid", res["mermaid"], "```", ""]
    return "\n".join(L)


def chart(res, path):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return "matplotlib not available; chart skipped"
    colors = {"high": "#c0392b", "elevated": "#e0a030", "low": "#3c8d50", "unscored": "#999999"}
    roles = list(res["by_role"].values())
    if not roles:
        return "no edges; chart skipped"
    fig, axes = plt.subplots(len(roles), 1, figsize=(7, 1.2 + 0.45 * sum(len(r["countries"]) for r in roles) + 0.6 * len(roles)),
                             squeeze=False)
    for ax, r in zip(axes[:, 0], roles):
        cs = list(reversed(r["countries"]))
        ax.barh([c["country"] for c in cs], [c["share_of_mapped"] * 100 for c in cs],
                color=[colors[c["band"]] for c in cs])
        ax.set_title("%s: share of mapped weight by country (%s)" % (r["role"], r["basis"]), fontsize=9)
        ax.set_xlim(0, 100)
        ax.set_xlabel("%")
    fig.tight_layout()
    try:
        fig.savefig(path, dpi=130)
    except OSError as ex:
        return "chart not written: %s" % ex
    finally:
        plt.close(fig)
    return "chart written to %s" % path


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("input", help="network JSON (see schema above)")
    p.add_argument("--scenario", action="append", default=None, help="country code to disrupt (repeatable); overrides the file")
    p.add_argument("--out-md", default=None, help="write the result tables and Mermaid diagram as Markdown")
    p.add_argument("--out-json", default=None, help="also write the JSON result to this file (UTF-8)")
    p.add_argument("--chart", default=None, help="write a PNG bar chart (needs matplotlib)")
    p.add_argument("--strict", action="store_true",
                   help="exit 3 and write no files if any strict issue is found (see strict_issues)")
    a = p.parse_args(argv)
    try:
        with open(a.input, encoding="utf-8-sig") as f:
            data = json.load(f)
        if a.scenario:
            if not isinstance(data, dict):
                raise InputError("input must be a JSON object")
            data["scenarios"] = a.scenario
        res = analyse(data)
    except (OSError, ValueError) as ex:   # ValueError covers InputError and JSONDecodeError
        print("error: %s" % ex, file=sys.stderr)
        return 2
    except (TypeError, AttributeError, KeyError) as ex:
        print("error: malformed input (%s: %s)" % (type(ex).__name__, ex), file=sys.stderr)
        return 2
    if a.strict and res["strict_issues"]:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        for msg in res["strict_issues"]:
            print("error: %s" % msg, file=sys.stderr)
        print("error: --strict: no output files written", file=sys.stderr)
        return 3
    if a.chart:
        res["chart"] = chart(res, a.chart)
    text = json.dumps(res, ensure_ascii=False, indent=2)
    try:
        if a.out_md:
            with open(a.out_md, "w", encoding="utf-8") as f:
                f.write(to_markdown(res))
        if a.out_json:
            with open(a.out_json, "w", encoding="utf-8") as f:
                f.write(text)
    except OSError as ex:
        print("error: cannot write output: %s" % ex, file=sys.stderr)
        return 2
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
