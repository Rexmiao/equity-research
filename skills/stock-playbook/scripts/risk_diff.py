#!/usr/bin/env python3
"""10-K risk-factor diff and EBITDA impact scenarios (stock-playbook play 1).

Three subcommands:

  extract   pull Item 1A "Risk Factors" out of a saved 10-K (.htm/.html or .txt) and
            split it into individual risk factors (heading + body).
  diff      compare two extracted sets (prior year vs current year) and classify each
            risk factor as new / removed / substantially modified / minor edit / unchanged.
  scenario  turn low / base / high assumptions for chosen risks into EBITDA impact
            ranges in $ and as % of a baseline EBITDA.

Usage:
    python risk_diff.py extract amd-20241228.htm --out prior.json
    python risk_diff.py extract amd-20251227.htm --out current.json --out-md current.md
    python risk_diff.py diff prior.json current.json --out diff.json --out-md diff.md
    python risk_diff.py scenario scenario_input.json --out-md scenario.md --chart scenario.png

Every subcommand prints a JSON result to stdout. "extract" prints a summary (headings,
word counts, warnings) and writes the full set, bodies included, to --out (required),
because the bodies are long. --out-md writes the result tables as Markdown. --chart
(scenario only) writes a PNG if matplotlib is installed; otherwise it is skipped with
a note. Standard library only; deterministic; never invents data.

extract: rules
--------------
* HTML is flattened to lines: block tags (div, p, br, tr, li, h1-h6, table) end a line,
  table cells are joined with a space. Each line records whether its text is bold
  (font-weight >= 600, <b>, <strong>) and italic. Script/style and display:none blocks
  (the hidden inline-XBRL header) are skipped. Page furniture is dropped: lines that are
  only a page number, a roman numeral or "Table of Contents".
* Start of Item 1A: a short line that begins "Item 1A" (any spacing, optional ".", ":",
  dash) and either says "Risk Factors" or is followed by a line that does. Table-of-
  contents hits look the same, so every candidate is measured to its end marker and the
  candidate with the LONGEST span wins (the TOC entry spans a few lines only).
* End: the first later short line that begins "Item 1B", "Item 1C" or "Item 2".
* Headings (--heading-style auto, the default, tries these in order):
    bold    lines that are >= 80% bold (by characters), or a bold lead-in that ends
            with ".", "?" or ":" at the start of a paragraph (inline heading);
    italic  the same with italic, used when no bold heading is found;
    marked  lines starting with "## " (mark headings by hand in a .txt file);
    text    plain-text fallback: a single-sentence line of 6-70 words ending in ".",
            followed by a longer paragraph. Weakest; check the result.
  A bold line that does not end in . ? ! : and has fewer than 12 words is a CATEGORY
  header ("Legal and Regulatory Risks"), kept as the category of the risks below it.
  A heading line followed by another heading line that starts in lower case is one
  heading wrapped over two blocks; the two are joined and classified again.
  Text before the first heading (intro, "Risk Factors Summary" bullets) is the preamble
  and is not a risk factor.
  Known limit: one style is used per filing. In a bold-headed filing, italic
  sub-headings are read as body text of the risk above them (and vice versa); mark
  headings with "## " in a .txt copy if a filing mixes styles.
* A paragraph that does not end in sentence punctuation and is followed by one that
  starts in lower case is joined to it (a page break split it).

diff: rules
-----------
* Text is normalised (lower case, curly quotes and dashes unified, whitespace
  collapsed) and compared as word sequences with difflib.SequenceMatcher(autojunk=False).
* score = 0.35 x heading similarity + 0.65 x body similarity   (each 0..1).
* Pairs are matched one-to-one, greedily from the highest score down (ties broken by
  order), and only if score >= MATCH_MIN (default 0.50) OR heading similarity >=
  HEAD_MATCH (default 0.90). The second rule keeps a risk whose heading stayed but
  whose body was rewritten from showing up as "new" plus "removed"; such pairs carry
  "matched_on_heading_only": true.
* Matched pairs are classified:
      unchanged               score >= 0.98 AND no added or removed sentence
      minor edit              0.90 <= score < 0.98, or score >= 0.98 with at least one
                              added or removed sentence (status_reason
                              "sentence-level change")
      substantially modified  score < 0.90
  A long risk can gain a whole new passage and still score >= 0.98 (body similarity
  is 2N / (2N + k) for k new words in an N-word body), hence the sentence check.
  Unmatched current risks are "new"; unmatched prior risks are "removed".
  Thresholds can be changed with --match-min, --heading-match-min, --minor-min,
  --unchanged-min, --sentence-min.
* Sentences: bodies are split on . ? ! followed by a capital letter or quote (common
  abbreviations such as U.S., e.g., Inc. are protected; a protected abbreviation still
  ends a sentence when the next word is a common sentence opener such as We, Our, The,
  In, If, This, These, It, However). A sentence ending in an abbreviation and followed
  by any other capitalised word is not split ("...outside the U.S. Tariffs could...").
  A current sentence is "added" if no sentence in the matched prior risk has word
  similarity >= SENT_MIN (default 0.85); "removed" sentences are the reverse. Computed
  for every matched pair.
* New risks: best_prior_score is the best exact score against any prior risk when it
  is >= the pre-filter floor (min(match-min, 0.30)); below that it is null with a
  best_prior_note, because pairs under the floor are skipped, not scored.
* Reorganisation hint: for each new risk, the share of its sentences that near-match
  (>= SENT_MIN) a sentence ANYWHERE in the prior set, and which prior risks hold them;
  >= 50% is flagged "possibly reorganised". Same, reversed, for removed risks.
  Diffing is mechanical: read every flagged risk before calling it new.

scenario: input schema (JSON)
-----------------------------
{
  "company": "AMD", "currency": "USD",
  "baseline": {
    "period": "TTM to 2026-09-26",
    "ebitda": 11096000000,                      # either a value ...
    "operating_income": {"terms": [{"label": "FY2025", "val": 3694000000},
                                   {"label": "less 9M 2025", "val": -1942000000},
                                   {"label": "9M 2026", "val": 6298000000}]},
    "d_and_a": [{"name": "D&A", "val": 860000000},          # ... or OI + D&A parts,
                {"name": "Amortization", "terms": [...]}],  # each a val or terms
    "revenue": 45436000000,                     # optional default revenue base
    "sources": ["S2", "S3"]
  },
  "weights": {"low": 0.25, "base": 0.5, "high": 0.25},   # optional, USER-supplied only
  "risks": [
    {"id": "N1", "heading": "...", "method": "revenue_at_risk",
     "horizon": "annual_run_rate",                # required: annual_run_rate | one_off
     "revenue_base": 45436000000,                 # optional, default baseline.revenue
     "revenue_at_risk_pct": {"low": 0.01, "base": 0.02, "high": 0.04},
     "contribution_margin": 0.55,                 # scalar or {"low","base","high"}
     "basis": "why these numbers", "chosen_by": "Claude"},
    {"id": "N2", "heading": "...", "method": "direct_cost", "horizon": "one_off",
     "cost": {"low": 50000000, "base": 100000000, "high": 200000000},
     "basis": "...", "chosen_by": "user"}
  ]
}
All amounts are in currency units (dollars), not millions; the Markdown divides by 1e6.
A baseline below 1,000,000 in absolute value triggers a warning that the inputs look like
millions. "horizon" says whether an impact recurs every year (annual_run_rate) or lands
once (one_off); the stacked total is also split by horizon, because adding a one-off
charge to a run-rate loss and dividing by 12-month EBITDA mixes time bases.
Formulas (all impacts are reductions, reported as negative numbers):
    baseline EBITDA            = ebitda, or operating income + sum(D&A parts)  (Calculation)
    revenue_at_risk impact_L   = -(revenue_base x revenue_at_risk_pct_L x contribution_margin_L)
    direct_cost impact_L       = -cost_L
    % of baseline              = impact_L / baseline EBITDA       (None if baseline <= 0)
    stacked total_L            = sum over risks of impact_L, for L in low, base, high
                                 (also per horizon: annual_run_rate, one_off)
    pro-forma EBITDA_L         = baseline + stacked total_L
    weighted (only with user weights) = sum_L weight_L x impact_L
Each level must satisfy low <= base <= high; percentages and margins lie in [0, 1];
costs are >= 0; weights are >= 0 and sum to 1. No probabilities are invented: the
stacked totals assume every listed risk lands at the same level together, which is a
stress range, not an expected value.

Outputs: JSON (stdout and --out), Markdown tables (--out-md), PNG (--chart, optional).
"""
import argparse
import datetime as dt
import difflib
import hashlib
import html
import json
import os
import re
import sys
from html.parser import HTMLParser

LEVELS = ("low", "base", "high")
HORIZONS = ("annual_run_rate", "one_off")
MATCH_MIN = 0.50
HEAD_MATCH = 0.90
MINOR_MIN = 0.90
UNCHANGED_MIN = 0.98
SENT_MIN = 0.85
REORG_SHARE = 0.50
W_HEAD, W_BODY = 0.35, 0.65

BLOCK_TAGS = {"div", "p", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table", "ul", "ol",
              "section", "article", "blockquote", "hr", "center"}
CELL_TAGS = {"td", "th"}
VOID_TAGS = {"br", "hr", "img", "meta", "link", "input", "col", "area", "base", "wbr", "param", "source"}
SKIP_TAGS = {"script", "style", "head", "title"}

START_RE = re.compile(r"^\s*(?:part\s+i\s*[,.\-–—]?\s*)?item\s*1a\b\s*[.:\-–—]*\s*(risk\s+factors)?",
                      re.I)
END_RE = re.compile(r"^\s*(?:part\s+i+\s*[,.\-–—]?\s*)?item\s*(1b|1c|2)\b(?![.\d]*\d)", re.I)
RF_RE = re.compile(r"^\s*risk\s+factors\b", re.I)
FURNITURE_RE = re.compile(r"^\s*(table of contents|page \d+|\d{1,3}|[ivxlc]{1,6}|-\s*\d{1,3}\s*-)\s*$", re.I)
ABBREV = ["U.S.", "U.K.", "E.U.", "e.g.", "i.e.", "Inc.", "Ltd.", "Co.", "Corp.", "No.", "vs.", "etc.", "Jr.",
          "S.A.", "N.V.", "B.V.", "plc.", "Mr.", "Ms.", "Dr.", "St.", "approx.", "Nos.", "Ph.D.", "L.P.", "LLC."]


class InputError(Exception):
    pass


# ----------------------------------------------------------------------------- text utils

def norm(s):
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = s.replace("–", "-").replace("—", "-").replace("‑", "-").replace("‐", "-").replace("\xa0", " ").replace("​", "")
    return re.sub(r"\s+", " ", s).strip()


def words(s):
    return re.findall(r"[a-z0-9]+(?:['.][a-z0-9]+)*", norm(s).lower())


def ratio(a, b):
    """Word-level similarity 0..1 (1.0 for two empty sequences)."""
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


SENT_OPENERS = ("We", "Our", "The", "In", "If", "This", "These", "That", "Those", "There", "It", "Its", "As",
                "Any", "Such", "However", "Additionally", "Moreover", "Furthermore", "Also", "For", "When",
                "While", "Although", "Because", "Many", "Some", "Certain", "Accordingly", "Further")
_OPENER_SPLIT = re.compile(r"(?<=․)\s+(?=(?:" + "|".join(SENT_OPENERS) + r")\b)")


def split_sentences(text):
    t = norm(text)
    for ab in ABBREV:
        t = re.sub(r"(?<![A-Za-z])" + re.escape(ab), ab.replace(".", "․"), t)
    t = _OPENER_SPLIT.sub("\n", t)  # a protected abbreviation that ends a sentence
    parts = re.split(r"(?<=[.?!])[\"')\]]?\s+(?=[\"'(\[]?[A-Z0-9])|\n", t)
    out = []
    for p in parts:
        p = p.replace("․", ".").strip()
        if p:
            out.append(p)
    return out


# ----------------------------------------------------------------------------- HTML -> lines

def _style_flags(tag, attrs):
    a = dict(attrs)
    style = (a.get("style") or "").lower().replace(" ", "")
    bold = italic = hidden = None
    if tag in ("b", "strong"):
        bold = True
    if tag in ("i", "em"):
        italic = True
    m = re.search(r"font-weight:(\d+|bold|bolder|normal|lighter)", style)
    if m:
        v = m.group(1)
        bold = (v in ("bold", "bolder")) or (v.isdigit() and int(v) >= 600)
    m = re.search(r"font-style:(italic|oblique|normal)", style)
    if m:
        italic = m.group(1) != "normal"
    if "display:none" in style:
        hidden = True
    return bold, italic, hidden


class _Flattener(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []  # (tag, bold, italic, hidden)
        self.lines = []
        self.runs = []  # current line: list of [text, bold, italic]
        self.skip = 0

    def _state(self):
        b = i = h = False
        for _, sb, si, sh in self.stack:
            if sb is not None:
                b = sb
            if si is not None:
                i = si
            if sh:
                h = True
        return b, i, h

    def _flush(self):
        if self.runs:
            text = "".join(r[0] for r in self.runs)
            if text.strip():
                self.lines.append({"runs": self.runs})
        self.runs = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in SKIP_TAGS:
            self.skip += 1
            return
        if tag in BLOCK_TAGS:
            self._flush()
        elif tag in CELL_TAGS:
            self.runs.append([" ", False, False])
        if tag in VOID_TAGS:
            return
        b, i, h = _style_flags(tag, attrs)
        self.stack.append((tag, b, i, h))

    def handle_startendtag(self, tag, attrs):
        if tag.lower() in BLOCK_TAGS:
            self._flush()

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in SKIP_TAGS:
            self.skip = max(0, self.skip - 1)
            return
        if tag in BLOCK_TAGS:
            self._flush()
        for k in range(len(self.stack) - 1, -1, -1):
            if self.stack[k][0] == tag:
                del self.stack[k:]
                break

    def handle_data(self, data):
        if self.skip:
            return
        b, i, h = self._state()
        if h:
            return
        self.runs.append([data, b, i])

    def close(self):
        super().close()
        self._flush()


def _line_from_runs(runs):
    """Merge runs into text with bold/italic fractions and the bold/italic lead-in."""
    text = norm("".join(r[0] for r in runs))
    total = sum(len(r[0].strip()) for r in runs) or 1
    bold = sum(len(r[0].strip()) for r in runs if r[1]) / total
    ital = sum(len(r[0].strip()) for r in runs if r[2]) / total
    leads = {}
    for k, flag in ((1, "bold"), (2, "italic")):
        lead = []
        for r in runs:
            if r[k] or not r[0].strip():
                lead.append(r[0])
            else:
                break
        lt = norm("".join(lead))
        if lt and len(lt) < len(text):
            leads[flag] = lt
    return {"text": text, "bold": bold, "italic": ital, "lead": leads}


def html_to_lines(raw):
    p = _Flattener()
    p.feed(raw)
    p.close()
    return [_line_from_runs(l["runs"]) for l in p.lines]


def text_to_lines(raw):
    out = []
    for ln in raw.splitlines():
        t = norm(ln)
        if t:
            out.append({"text": t, "bold": 0.0, "italic": 0.0, "lead": {}})
    return out


# ----------------------------------------------------------------------------- extract

def find_item_1a(lines):
    """Return (start_idx, end_idx, end_marker, candidates). end_idx is exclusive."""
    cands = []
    for i, l in enumerate(lines):
        t = l["text"]
        if len(t) > 80:
            continue
        m = START_RE.match(t)
        if not m:
            continue
        rest = t[m.end():].strip()
        has_rf = bool(m.group(1))
        if not has_rf:
            nxt = lines[i + 1]["text"] if i + 1 < len(lines) else ""
            if rest or not RF_RE.match(nxt):
                continue
        elif rest and not re.fullmatch(r"[\d\s.\-]*", rest):
            continue
        end, marker = None, None
        for j in range(i + 1, len(lines)):
            tj = lines[j]["text"]
            if len(tj) <= 120 and END_RE.match(tj):
                end, marker = j, tj
                break
        span = (end if end is not None else len(lines)) - i
        cands.append({"line": i, "text": t, "end_line": end, "end_marker": marker, "span_lines": span})
    if not cands:
        raise InputError("No 'Item 1A' heading found. Is this a 10-K? For a .txt file, check that "
                         "'Item 1A' and 'Risk Factors' start a line.")
    best = max(cands, key=lambda c: (c["end_line"] is not None, c["span_lines"], -c["line"]))
    if best["end_line"] is None:
        best_end = len(lines)
    else:
        best_end = best["end_line"]
    return best["line"], best_end, best["end_marker"], cands


def _is_sentence_end(t):
    return bool(re.search(r"[.?!:]['\")\]]?$", t))


def _classify_heading(t):
    """'risk' for a risk-factor heading, 'category' for a group header."""
    n = len(t.split())
    if _is_sentence_end(t) or n >= 12:
        return "risk"
    return "category"


def split_risks(lines, style="auto"):
    """lines: list of dicts within Item 1A (title line excluded). Returns (style, preamble, risks)."""
    body_lines = [l for l in lines if not FURNITURE_RE.match(l["text"])]

    def detect(flag):
        found = 0
        for l in body_lines:
            frac = l["bold"] if flag == "bold" else l["italic"]
            if (frac >= 0.8 and len(l["text"]) >= 15 and _classify_heading(l["text"]) == "risk") or \
                    (flag in l["lead"] and _is_sentence_end(l["lead"][flag]) and len(l["lead"][flag].split()) >= 4):
                found += 1
        return found

    if style == "auto":
        if any(l["text"].startswith("## ") for l in body_lines):
            style = "marked"
        elif detect("bold") >= 2:
            style = "bold"
        elif detect("italic") >= 2:
            style = "italic"
        else:
            style = "text"

    items = []  # (kind, text) with kind in heading/category/para
    for k, l in enumerate(body_lines):
        t = l["text"]
        if style == "marked":
            if t.startswith("## "):
                h = t[3:].strip()
                items.append((_classify_heading(h) if not h.endswith(":") else "risk", h))
            else:
                items.append(("para", t))
            continue
        if style in ("bold", "italic"):
            frac = l[style]
            if frac >= 0.8 and len(t) >= 3:
                kind = _classify_heading(t)
                if kind == "category" and len(t) > 150:
                    kind = "para"
                items.append((kind, t))
                continue
            lead = l["lead"].get(style)
            if lead and _is_sentence_end(lead) and len(lead.split()) >= 4:
                items.append(("risk", lead))
                items.append(("para", t[len(lead):].strip()))
                continue
            items.append(("para", t))
            continue
        # plain-text heuristic
        n = len(t.split())
        nxt = next((x["text"] for x in body_lines[k + 1:k + 2]), "")
        single = len(split_sentences(t)) == 1
        if 6 <= n <= 70 and t.endswith(".") and single and len(nxt) > 1.3 * len(t):
            items.append(("risk", t))
        else:
            items.append(("para", t))

    # a heading wrapped over two blocks: "We may be unable to protect" / "our intellectual property."
    merged = []
    for kind, t in items:
        if merged and kind in ("risk", "category") and merged[-1][0] in ("risk", "category") \
                and t[:1].islower() and not _is_sentence_end(merged[-1][1]):
            joined = merged[-1][1] + " " + t
            merged[-1] = (_classify_heading(joined), joined)
            continue
        merged.append((kind, t))
    items = merged

    preamble, risks, category, cur = [], [], None, None
    for kind, t in items:
        if kind == "category":
            category = t
            if cur is None:
                preamble.append(t)
            continue
        if kind == "risk":
            if cur is not None and not cur["paras"]:
                cur["heading"] = cur["heading"] + " " + t  # heading wrapped over two lines
                continue
            cur = {"category": category, "heading": t, "paras": []}
            risks.append(cur)
            continue
        if cur is None:
            preamble.append(t)
        else:
            if cur["paras"] and not _is_sentence_end(cur["paras"][-1]) and t[:1].islower():
                cur["paras"][-1] = cur["paras"][-1] + " " + t
            else:
                cur["paras"].append(t)
    out = []
    for n, r in enumerate(risks, 1):
        body = "\n\n".join(r["paras"])
        out.append({"id": f"R{n:02d}", "category": r["category"], "heading": r["heading"], "body": body,
                    "paragraphs": len(r["paras"]), "words": len(words(r["heading"] + " " + body))})
    return style, "\n".join(preamble), out


def read_source(path):
    if not os.path.isfile(path):
        raise InputError(f"File not found: {path}")
    with open(path, "rb") as f:
        raw = f.read()
    try:
        txt = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        txt = raw.decode("cp1252", errors="replace")
    return raw, txt


def extract(path, style="auto"):
    raw, txt = read_source(path)
    is_html = path.lower().endswith((".htm", ".html", ".xhtml")) or bool(re.search(r"<(html|div|p|body)\b", txt[:5000], re.I))
    lines = html_to_lines(txt) if is_html else text_to_lines(txt)
    if not lines:
        raise InputError("No text found in the file.")
    s, e, marker, cands = find_item_1a(lines)
    first = s + 1
    if s + 1 < len(lines) and RF_RE.match(lines[s + 1]["text"]) and len(lines[s + 1]["text"]) < 30:
        first = s + 2
    section = lines[first:e]
    used, preamble, risks = split_risks(section, style)
    warnings = []
    if marker is None:
        warnings.append("No Item 1B / 1C / 2 marker after Item 1A; the section runs to the end of the file.")
    if len(cands) > 1:
        warnings.append(f"{len(cands)} 'Item 1A' candidates (table of contents and cross-references); "
                        f"used the longest span, starting at line {s}.")
    if len(risks) < 5:
        warnings.append(f"Only {len(risks)} risk factors found; check the heading style (--heading-style).")
    if used == "text":
        warnings.append("Plain-text heading heuristic used; headings may be wrong. Mark them with '## ' to be sure.")
    long_heads = [r["id"] for r in risks if len(r["heading"].split()) > 90]
    if long_heads:
        warnings.append(f"Very long headings (possible paragraph mis-read as heading): {', '.join(long_heads)}")
    empty = [r["id"] for r in risks if not r["body"]]
    if empty:
        warnings.append(f"Risk factors with no body text: {', '.join(empty)}")
    sec_chars = sum(len(l["text"]) for l in section)
    return {
        "tool": "risk_diff.py extract",
        "source": {"file": os.path.abspath(path), "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw),
                   "format": "html" if is_html else "text"},
        "item_1a": {"start_line": s, "end_line": e, "start_text": lines[s]["text"], "end_marker": marker,
                    "chars": sec_chars, "candidates": cands},
        "heading_style_used": used,
        "preamble": {"chars": len(preamble), "text": preamble},
        "categories": sorted({r["category"] for r in risks if r["category"]}, key=lambda c: [r["category"] for r in risks].index(c)),
        "count": len(risks),
        "risks": risks,
        "warnings": warnings,
    }


# ----------------------------------------------------------------------------- diff

def _prep(r):
    sents = split_sentences(r.get("body", ""))
    return {"hw": words(r.get("heading", "")), "bw": words(r.get("body", "")),
            "sents": sents, "sw": [words(x) for x in sents]}


def _best_sentence(sw, pool):
    """Best similarity of word list sw against a pool of (key, words); returns (score, key)."""
    best, key = 0.0, None
    if not sw:
        return 1.0, None
    for k, pw in pool:
        if not pw:
            continue
        sm = difflib.SequenceMatcher(None, sw, pw, autojunk=False)
        if sm.real_quick_ratio() <= best or sm.quick_ratio() <= best:
            continue
        r = sm.ratio()
        if r > best:
            best, key = r, k
            if r >= 0.999:
                break
    return best, key


def _sentence_changes(a, b, sent_min):
    """Sentences of b with no match >= sent_min in a (added), and of a not in b (removed)."""
    def missing(src, dst):
        pool = list(enumerate(dst["sw"]))
        exact = {" ".join(w) for w in dst["sw"]}
        out = []
        for s, sw in zip(src["sents"], src["sw"]):
            if not sw or " ".join(sw) in exact:
                continue
            sc, _ = _best_sentence(sw, pool)
            if sc < sent_min:
                out.append({"sentence": s, "best_similarity": round(sc, 3)})
        return out
    return missing(b, a), missing(a, b)


def _found_elsewhere(src, others, sent_min):
    """Share of src's sentences that near-match a sentence anywhere in `others` (list of (id, prep))."""
    pool, exact = [], {}
    for rid, p in others:
        for sw in p["sw"]:
            pool.append((rid, sw))
            exact.setdefault(" ".join(sw), rid)
    n = hits = 0
    where = {}
    for sw in src["sw"]:
        if len(sw) < 4:
            continue
        n += 1
        key = " ".join(sw)
        if key in exact:
            rid, sc = exact[key], 1.0
        else:
            sc, rid = _best_sentence(sw, pool)
        if sc >= sent_min:
            hits += 1
            where[rid] = where.get(rid, 0) + 1
    share = hits / n if n else 0.0
    return {"sentences": n, "found": hits, "share": round(share, 3),
            "where": [{"id": k, "sentences": v} for k, v in sorted(where.items(), key=lambda kv: (-kv[1], kv[0]))]}


def diff(prior, current, match_min=MATCH_MIN, minor_min=MINOR_MIN, unchanged_min=UNCHANGED_MIN, sent_min=SENT_MIN,
         head_match=HEAD_MATCH):
    for name, s in (("prior", prior), ("current", current)):
        if not isinstance(s, dict) or not isinstance(s.get("risks"), list):
            raise InputError(f"{name}: expected the JSON written by 'extract' (an object with a 'risks' list).")
        for r in s["risks"]:
            if "heading" not in r or "id" not in r:
                raise InputError(f"{name}: every risk needs 'id' and 'heading'.")
    if not (0 < match_min <= minor_min <= unchanged_min <= 1):
        raise InputError("Thresholds must satisfy 0 < match-min <= minor-min <= unchanged-min <= 1.")
    if not (0 < head_match <= 1 and 0 < sent_min <= 1):
        raise InputError("heading-match-min and sentence-min must lie in (0, 1].")
    P = [(r, _prep(r)) for r in prior["risks"]]
    C = [(r, _prep(r)) for r in current["risks"]]
    floor = min(match_min, 0.3)
    pairs = []
    best_for_cur = {}
    for ci, (cr, cp) in enumerate(C):
        for pi, (pr, pp) in enumerate(P):
            hs = ratio(cp["hw"], pp["hw"])
            sm = difflib.SequenceMatcher(None, cp["bw"], pp["bw"], autojunk=False)
            ub = W_HEAD * hs + W_BODY * sm.quick_ratio()
            if ub < floor and hs < head_match:
                continue
            bs = sm.ratio() if (cp["bw"] or pp["bw"]) else 1.0
            sc = W_HEAD * hs + W_BODY * bs
            pairs.append((sc, hs, bs, pi, ci))
            if ci not in best_for_cur or sc > best_for_cur[ci][0]:
                best_for_cur[ci] = (sc, pi)
    pairs.sort(key=lambda x: (-x[0], x[3], x[4]))
    used_p, used_c, match = set(), set(), {}
    for sc, hs, bs, pi, ci in pairs:
        if sc < match_min and hs < head_match:
            continue
        if pi in used_p or ci in used_c:
            continue
        used_p.add(pi)
        used_c.add(ci)
        match[ci] = (sc, hs, bs, pi)
    items = []
    for ci, (cr, cp) in enumerate(C):
        if ci in match:
            sc, hs, bs, pi = match[ci]
            pr, pp = P[pi]
            status = "unchanged" if sc >= unchanged_min else ("minor edit" if sc >= minor_min else "substantially modified")
            it = {"status": status, "current_id": cr["id"], "prior_id": pr["id"], "heading": cr["heading"],
                  "prior_heading": pr["heading"], "category": cr.get("category"),
                  "score": round(sc, 3), "heading_sim": round(hs, 3), "body_sim": round(bs, 3),
                  "words_current": len(cp["bw"]), "words_prior": len(pp["bw"])}
            if sc < match_min:
                it["matched_on_heading_only"] = True
            added, removed = _sentence_changes(pp, cp, sent_min)
            it["added_sentences"] = added
            it["removed_sentences"] = removed
            if status == "unchanged" and (added or removed):
                it["status"] = "minor edit"
                it["status_reason"] = "sentence-level change"
        else:
            b = best_for_cur.get(ci)
            exact = b is not None and b[0] >= floor
            it = {"status": "new", "current_id": cr["id"], "prior_id": None, "heading": cr["heading"],
                  "category": cr.get("category"), "words_current": len(cp["bw"]),
                  "best_prior_score": round(b[0], 3) if exact else None,
                  "best_prior_id": P[b[1]][0]["id"] if exact else None}
            if not exact:
                it["best_prior_note"] = f"no prior risk scores >= {floor:.2f} (pairs below are skipped, not scored)"
            fe = _found_elsewhere(cp, [(pr["id"], pp) for pr, pp in P], sent_min)
            it["sentences_found_in_prior"] = fe
            it["possibly_reorganised"] = fe["share"] >= REORG_SHARE
        items.append(it)
    for pi, (pr, pp) in enumerate(P):
        if pi in used_p:
            continue
        fe = _found_elsewhere(pp, [(cr["id"], cp) for cr, cp in C], sent_min)
        items.append({"status": "removed", "current_id": None, "prior_id": pr["id"], "heading": pr["heading"],
                      "category": pr.get("category"), "words_prior": len(pp["bw"]),
                      "sentences_found_in_current": fe, "possibly_reorganised": fe["share"] >= REORG_SHARE})
    order = ["new", "substantially modified", "minor edit", "unchanged", "removed"]
    counts = {k: sum(1 for i in items if i["status"] == k) for k in order}
    return {
        "tool": "risk_diff.py diff",
        "prior": {"source": prior.get("source", {}).get("file"), "sha256": prior.get("source", {}).get("sha256"),
                  "count": len(P)},
        "current": {"source": current.get("source", {}).get("file"), "sha256": current.get("source", {}).get("sha256"),
                    "count": len(C)},
        "method": {"score": f"{W_HEAD} x heading similarity + {W_BODY} x body similarity (difflib word sequences)",
                   "match_min": match_min, "heading_match_min": head_match, "minor_min": minor_min, "unchanged_min": unchanged_min,
                   "sentence_min": sent_min, "reorganised_share": REORG_SHARE},
        "counts": counts,
        "items": items,
        "note": "Mechanical text comparison. Reworded or reorganised risks can show as new or removed; "
                "read every flagged risk in the filings before relying on the classification.",
    }


# ----------------------------------------------------------------------------- scenario

def _num(x, what):
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        raise InputError(f"{what} must be a number, got {x!r}.")
    if x != x or x in (float("inf"), float("-inf")):
        raise InputError(f"{what} must be finite.")
    return float(x)


def _levels(v, what, lo=None, hi=None):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        d = {k: _num(v, what) for k in LEVELS}
    elif isinstance(v, dict):
        missing = [k for k in LEVELS if k not in v]
        if missing:
            raise InputError(f"{what}: missing {', '.join(missing)} (need low, base, high).")
        d = {k: _num(v[k], f"{what}.{k}") for k in LEVELS}
    else:
        raise InputError(f"{what}: give a number or an object with low, base, high.")
    for k in LEVELS:
        if lo is not None and d[k] < lo or hi is not None and d[k] > hi:
            raise InputError(f"{what}.{k} = {d[k]} is outside [{lo}, {hi}].")
    if not d["low"] <= d["base"] <= d["high"]:
        raise InputError(f"{what}: need low <= base <= high, got {d['low']}, {d['base']}, {d['high']}.")
    return d


def _amount(v, what):
    """A number, or {"val": x}, or {"terms": [{"label", "val"}, ...]} summed."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return _num(v, what), [{"label": what, "val": float(v)}]
    if isinstance(v, dict):
        if "terms" in v:
            terms = v["terms"]
            if not isinstance(terms, list) or not terms:
                raise InputError(f"{what}.terms must be a non-empty list.")
            out = []
            for i, t in enumerate(terms):
                if not isinstance(t, dict) or "val" not in t:
                    raise InputError(f"{what}.terms[{i}] needs a 'val'.")
                out.append({"label": t.get("label", f"term {i + 1}"), "val": _num(t["val"], f"{what}.terms[{i}].val")})
            return sum(t["val"] for t in out), out
        if "val" in v:
            return _num(v["val"], f"{what}.val"), [{"label": v.get("name", what), "val": float(v["val"])}]
    raise InputError(f"{what}: give a number, {{'val': x}} or {{'terms': [...]}}.")


def baseline_ebitda(b):
    if not isinstance(b, dict):
        raise InputError("'baseline' must be an object.")
    parts = []
    if "ebitda" in b:
        if "operating_income" in b or "d_and_a" in b:
            raise InputError("baseline: give either 'ebitda' or 'operating_income' + 'd_and_a', not both.")
        val, terms = _amount(b["ebitda"], "baseline.ebitda")
        parts.append({"name": "EBITDA (as given)", "val": val, "terms": terms})
        how = "as given"
    else:
        if "operating_income" not in b or "d_and_a" not in b:
            raise InputError("baseline needs 'ebitda', or both 'operating_income' and 'd_and_a'.")
        oi, terms = _amount(b["operating_income"], "baseline.operating_income")
        parts.append({"name": "Operating income", "val": oi, "terms": terms})
        da = b["d_and_a"] if isinstance(b["d_and_a"], list) else [b["d_and_a"]]
        if not da:
            raise InputError("baseline.d_and_a is empty.")
        for i, x in enumerate(da):
            name = x.get("name", f"D&A part {i + 1}") if isinstance(x, dict) else f"D&A part {i + 1}"
            v, t = _amount(x, f"baseline.d_and_a[{i}]")
            if v < 0:
                raise InputError(f"baseline.d_and_a[{i}] is negative ({v}); D&A is added back as a positive amount.")
            parts.append({"name": name, "val": v, "terms": t})
        val = sum(p["val"] for p in parts)
        how = "Calculation: operating income + D&A (EBITDA proxy, not company-defined)"
    return val, parts, how


def scenario(spec):
    if not isinstance(spec, dict):
        raise InputError("Scenario input must be a JSON object.")
    base, parts, how = baseline_ebitda(spec.get("baseline"))
    rev_default = spec["baseline"].get("revenue")
    if rev_default is not None:
        rev_default, _ = _amount(rev_default, "baseline.revenue")
    risks = spec.get("risks")
    if not isinstance(risks, list) or not risks:
        raise InputError("'risks' must be a non-empty list.")
    weights = spec.get("weights")
    if weights is not None:
        if not isinstance(weights, dict) or any(k not in weights for k in LEVELS):
            raise InputError("weights: need low, base, high (user-supplied).")
        weights = {k: _num(weights[k], f"weights.{k}") for k in LEVELS}
        if any(w < 0 for w in weights.values()) or abs(sum(weights.values()) - 1) > 1e-9:
            raise InputError("weights must be >= 0 and sum to 1.")
    pct = (lambda x: x / base) if base > 0 else (lambda x: None)
    ids = set()
    rows = []
    for i, r in enumerate(risks):
        if not isinstance(r, dict):
            raise InputError(f"risks[{i}] must be an object.")
        rid = str(r.get("id") or f"risk {i + 1}")
        if rid in ids:
            raise InputError(f"Duplicate risk id {rid}.")
        ids.add(rid)
        m = r.get("method")
        hz = r.get("horizon")
        if hz not in HORIZONS:
            raise InputError(f"{rid}: 'horizon' must be one of {', '.join(HORIZONS)} (does the impact recur every "
                             f"year or land once?), got {hz!r}.")
        row = {"id": rid, "heading": r.get("heading", ""), "method": m, "horizon": hz, "basis": r.get("basis", ""),
               "chosen_by": r.get("chosen_by", "")}
        if m == "revenue_at_risk":
            rb = r.get("revenue_base", rev_default)
            if rb is None:
                raise InputError(f"{rid}: revenue_at_risk needs 'revenue_base' or baseline.revenue.")
            rb, _ = _amount(rb, f"{rid}.revenue_base")
            if rb <= 0:
                raise InputError(f"{rid}: revenue_base must be positive.")
            if "revenue_at_risk_pct" not in r or "contribution_margin" not in r:
                raise InputError(f"{rid}: revenue_at_risk needs 'revenue_at_risk_pct' and 'contribution_margin'.")
            p = _levels(r["revenue_at_risk_pct"], f"{rid}.revenue_at_risk_pct", 0, 1)
            cm = _levels(r["contribution_margin"], f"{rid}.contribution_margin", 0, 1)
            imp = {k: 0.0 - rb * p[k] * cm[k] for k in LEVELS}  # 0.0 - x avoids -0.0
            row.update({"revenue_base": rb, "revenue_at_risk_pct": p, "contribution_margin": cm,
                        "revenue_at_risk": {k: rb * p[k] for k in LEVELS},
                        "formula": "-(revenue_base x revenue_at_risk_pct x contribution_margin)"})
        elif m == "direct_cost":
            if "cost" not in r:
                raise InputError(f"{rid}: direct_cost needs 'cost' with low, base, high.")
            c = _levels(r["cost"], f"{rid}.cost", 0, None)
            imp = {k: 0.0 - c[k] for k in LEVELS}
            row.update({"cost": c, "formula": "-cost"})
        else:
            raise InputError(f"{rid}: method must be 'revenue_at_risk' or 'direct_cost', got {m!r}.")
        row["ebitda_impact"] = imp
        row["pct_of_baseline"] = {k: pct(imp[k]) for k in LEVELS}
        if weights:
            row["user_weighted_impact"] = sum(weights[k] * imp[k] for k in LEVELS)
        rows.append(row)
    total = {k: sum(r["ebitda_impact"][k] for r in rows) for k in LEVELS}
    out = {
        "tool": "risk_diff.py scenario",
        "company": spec.get("company"), "currency": spec.get("currency", "USD"),
        "baseline": {"ebitda": base, "how": how, "parts": parts, "period": spec["baseline"].get("period"),
                     "sources": spec["baseline"].get("sources", []), "label": "Calculation" if len(parts) > 1 else "as given"},
        "risks": rows,
        "stacked_total": {"ebitda_impact": total, "pct_of_baseline": {k: pct(total[k]) for k in LEVELS},
                          "pro_forma_ebitda": {k: base + total[k] for k in LEVELS},
                          "note": "Every listed risk at the same level at once: a stress range, not an expected value."},
        "stacked_total_by_horizon": {},
        "labels": "Inputs are Assumptions; impacts are Scenarios. No probabilities are implied.",
    }
    for hz in HORIZONS:
        sub = [r for r in rows if r["horizon"] == hz]
        if sub:
            th = {k: sum(r["ebitda_impact"][k] for r in sub) for k in LEVELS}
            out["stacked_total_by_horizon"][hz] = {"ids": [r["id"] for r in sub], "ebitda_impact": th,
                                                   "pct_of_baseline": {k: pct(th[k]) for k in LEVELS}}
    warns = []
    if base <= 0:
        warns.append("Baseline EBITDA is zero or negative; % of baseline is not meaningful and is left empty.")
    if 0 < abs(base) < 1e6:
        warns.append(f"Baseline EBITDA is {base:g}; inputs are expected in currency units, not millions. "
                     "The Markdown divides by 1e6 and will show near-zero amounts.")
    if len(out["stacked_total_by_horizon"]) > 1:
        warns.append("The combined total adds annual run-rate losses to one-off charges; read the per-horizon "
                     "totals as well.")
    if warns:
        out["warnings"] = warns
    if weights:
        out["user_weights"] = weights
        out["stacked_total"]["user_weighted_impact"] = sum(weights[k] * total[k] for k in LEVELS)
        out["user_weights_note"] = "Weights were supplied by the user; the weighted figure is only as good as they are."
    return out


# ----------------------------------------------------------------------------- markdown / chart

def _m(x):
    """Millions with thousands separators; amounts under 0.5 million print as <1 (with sign)."""
    if x is None:
        return "n/a"
    if 0 < abs(x) < 0.5e6:
        return "-<1" if x < 0 else "<1"
    return f"{x / 1e6:,.0f}"


def _unit(s):
    cur = s.get("currency") or "USD"
    return ("$ millions", "$m") if cur == "USD" else (f"{cur} millions", f"{cur} m")


def _p(x, d=2):
    return "n/a" if x is None else f"{x * 100:.{d}f}%"


def _cell(s, n=None):
    s = norm(str(s or "")).replace("|", "/")
    if n and len(s) > n:
        s = s[: n - 1].rstrip() + "…"
    return s


def md_extract(r):
    L = [f"**Item 1A** from `{os.path.basename(r['source']['file'])}` (sha256 {r['source']['sha256'][:12]}): "
         f"{r['count']} risk factors, heading style `{r['heading_style_used']}`, ends at "
         f"`{r['item_1a']['end_marker']}`.", "", "| ID | Category | Heading | Words |", "| --- | --- | --- | --- |"]
    for x in r["risks"]:
        L.append(f"| {x['id']} | {_cell(x['category'], 40)} | {_cell(x['heading'], 160)} | {x['words']} |")
    if r["warnings"]:
        L += ["", "Warnings:"] + [f"- {w}" for w in r["warnings"]]
    return "\n".join(L) + "\n"


def md_diff(d, max_sent=6):
    c = d["counts"]
    L = [f"Prior: {d['prior']['count']} risk factors; current: {d['current']['count']}.", "",
         "| Status | Count |", "| --- | --- |"]
    L += [f"| {k} | {v} |" for k, v in c.items()]
    L += ["", f"Score = {d['method']['score']}. Match >= {d['method']['match_min']} (or heading similarity >= "
              f"{d['method']['heading_match_min']}); minor edit >= "
              f"{d['method']['minor_min']}; unchanged >= {d['method']['unchanged_min']}; sentence match >= "
              f"{d['method']['sentence_min']}.", ""]
    news = [i for i in d["items"] if i["status"] == "new"]
    if news:
        L += ["### New", "", "| Current ID | Heading | Best prior match (score) | Sentences found in prior | Possibly reorganised |",
              "| --- | --- | --- | --- | --- |"]
        floor = min(d["method"]["match_min"], 0.3)
        for i in news:
            fe = i["sentences_found_in_prior"]
            bp = (f"{i['best_prior_id']} ({i['best_prior_score']:.3f})" if i["best_prior_score"] is not None
                  else f"none >= {floor:.2f}")
            L.append(f"| {i['current_id']} | {_cell(i['heading'], 200)} | {bp} | "
                     f"{fe['found']}/{fe['sentences']} ({_p(fe['share'], 0)}) | {'yes' if i['possibly_reorganised'] else 'no'} |")
        L.append("")
    mods = [i for i in d["items"] if i["status"] in ("substantially modified", "minor edit")]
    if mods:
        L += ["### Modified", "", "| Status | Current / prior ID | Heading | Score | Heading sim | Body sim | Added / removed sentences |",
              "| --- | --- | --- | --- | --- | --- | --- |"]
        for i in mods:
            st = i["status"] + (" (heading-only match)" if i.get("matched_on_heading_only") else "") + \
                 (f" ({i['status_reason']})" if i.get("status_reason") else "")
            L.append(f"| {st} | {i['current_id']} / {i['prior_id']} | {_cell(i['heading'], 160)} | {i['score']:.3f} | "
                     f"{i['heading_sim']:.3f} | {i['body_sim']:.3f} | {len(i['added_sentences'])} / {len(i['removed_sentences'])} |")
        L.append("")
        for i in mods:
            if not i["added_sentences"]:
                continue
            L.append(f"**{i['current_id']} added sentences** ({len(i['added_sentences'])}"
                     f"{', first ' + str(max_sent) if len(i['added_sentences']) > max_sent else ''}):")
            for s in i["added_sentences"][:max_sent]:
                L.append(f"- {_cell(s['sentence'], 400)}")
            L.append("")
    rem = [i for i in d["items"] if i["status"] == "removed"]
    if rem:
        L += ["### Removed", "", "| Prior ID | Heading | Sentences found in current | Possibly reorganised |",
              "| --- | --- | --- | --- |"]
        for i in rem:
            fe = i["sentences_found_in_current"]
            L.append(f"| {i['prior_id']} | {_cell(i['heading'], 200)} | {fe['found']}/{fe['sentences']} ({_p(fe['share'], 0)}) | "
                     f"{'yes' if i['possibly_reorganised'] else 'no'} |")
        L.append("")
    L.append(d["note"])
    return "\n".join(L) + "\n"


def md_scenario(s):
    b = s["baseline"]
    big, short = _unit(s)
    L = [f"Baseline EBITDA ({b['period'] or 'period not given'}): {_m(b['ebitda'])} ({big}). {b['how']}.", "",
         f"| Component | {big} |", "| --- | --- |"]
    for p in b["parts"]:
        L.append(f"| {_cell(p['name'])} | {_m(p['val'])} |")
    L += ["", f"| ID | Risk | Method | Horizon | Low {short} | Base {short} | High {short} | Low % | Base % | High % |",
          "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]

    def row(a, bcol, c, h, e, p):
        return (f"| {a} | {bcol} | {c} | {h} | {_m(e['low'])} | {_m(e['base'])} | {_m(e['high'])} | "
                f"{_p(p['low'])} | {_p(p['base'])} | {_p(p['high'])} |")
    for r in s["risks"]:
        L.append(row(r["id"], _cell(r["heading"], 90), r["method"], r["horizon"], r["ebitda_impact"], r["pct_of_baseline"]))
    t = s["stacked_total"]
    byh = s.get("stacked_total_by_horizon", {})
    if len(byh) > 1:
        for hz, v in byh.items():
            L.append(row(f"Subtotal {hz}", ", ".join(v["ids"]), "stacked", hz, v["ebitda_impact"], v["pct_of_baseline"]))
    L.append(row("Total", "all listed risks at the same level", "stacked", "mixed" if len(byh) > 1 else next(iter(byh), ""),
                 t["ebitda_impact"], t["pct_of_baseline"]))
    L += ["", f"Pro-forma EBITDA ({big}): low-impact {_m(t['pro_forma_ebitda']['low'])}, base {_m(t['pro_forma_ebitda']['base'])}, "
              f"high-impact {_m(t['pro_forma_ebitda']['high'])}. {t['note']}", "",
          "| ID | Inputs (Assumptions) | Chosen by | Basis |", "| --- | --- | --- | --- |"]
    for r in s["risks"]:
        if r["method"] == "revenue_at_risk":
            pr, cm = r["revenue_at_risk_pct"], r["contribution_margin"]
            inp = (f"revenue base {_m(r['revenue_base'])}; at risk {_p(pr['low'], 1)} / {_p(pr['base'], 1)} / {_p(pr['high'], 1)}; "
                   f"contribution margin {_p(cm['low'], 0)} / {_p(cm['base'], 0)} / {_p(cm['high'], 0)}")
        else:
            c = r["cost"]
            inp = f"cost {_m(c['low'])} / {_m(c['base'])} / {_m(c['high'])}"
        L.append(f"| {r['id']} | {inp} | {_cell(r['chosen_by'])} | {_cell(r['basis'], 600)} |")
    if "user_weights" in s:
        w = s["user_weights"]
        L += ["", f"User-supplied weights low/base/high {w['low']}/{w['base']}/{w['high']}: weighted total "
                  f"{_m(t['user_weighted_impact'])} ({big}). {s['user_weights_note']}"]
    for w in s.get("warnings", []):
        L += ["", f"Warning: {w}"]
    return "\n".join(L) + "\n"


def chart_scenario(s, path):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return "matplotlib not available; chart skipped"
    rows = s["risks"]
    labels = [r["id"] for r in rows] + ["Total"]
    base = [r["ebitda_impact"]["base"] / 1e6 for r in rows] + [s["stacked_total"]["ebitda_impact"]["base"] / 1e6]
    lo = [r["ebitda_impact"]["low"] / 1e6 for r in rows] + [s["stacked_total"]["ebitda_impact"]["low"] / 1e6]
    hi = [r["ebitda_impact"]["high"] / 1e6 for r in rows] + [s["stacked_total"]["ebitda_impact"]["high"] / 1e6]
    fig, ax = plt.subplots(figsize=(7, 0.5 * len(labels) + 1.5))
    y = list(range(len(labels)))[::-1]
    ax.barh(y, base, color="#4a6fa5")
    ax.errorbar(base, y, xerr=[[b - h for b, h in zip(base, hi)], [l - b for b, l in zip(base, lo)]],
                fmt="none", ecolor="#333333", capsize=3)
    ax.set_yticks(y)
    ax.set_yticklabels(labels)
    ax.axvline(0, color="#999999", lw=0.8)
    ax.set_xlabel(f"EBITDA impact, {s.get('currency', 'USD')} millions (bar = base, whiskers = low..high)")
    ax.set_title("Scenario ranges (Assumption-driven, not forecasts)")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


# ----------------------------------------------------------------------------- CLI

def _load_json(path):
    if not os.path.isfile(path):
        raise InputError(f"File not found: {path}")
    with open(path, encoding="utf-8-sig") as f:
        try:
            return json.load(f)
        except json.JSONDecodeError as e:
            raise InputError(f"{path}: invalid JSON ({e}).")


def _write(path, text):
    d = os.path.dirname(os.path.abspath(path))
    os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("extract", help="pull Item 1A out of a saved 10-K and split it into risk factors")
    e.add_argument("file")
    e.add_argument("--out", "--out-json", dest="out", required=True, help="full JSON (with bodies) is written here")
    e.add_argument("--out-md", default=None)
    e.add_argument("--heading-style", choices=["auto", "bold", "italic", "marked", "text"], default="auto")
    d = sub.add_parser("diff", help="compare prior vs current extracted risk factors")
    d.add_argument("prior")
    d.add_argument("current")
    d.add_argument("--out", "--out-json", dest="out", default=None)
    d.add_argument("--out-md", default=None)
    d.add_argument("--match-min", type=float, default=MATCH_MIN)
    d.add_argument("--minor-min", type=float, default=MINOR_MIN)
    d.add_argument("--unchanged-min", type=float, default=UNCHANGED_MIN)
    d.add_argument("--sentence-min", type=float, default=SENT_MIN)
    d.add_argument("--heading-match-min", type=float, default=HEAD_MATCH)
    s = sub.add_parser("scenario", help="EBITDA impact ranges from low/base/high assumptions")
    s.add_argument("input")
    s.add_argument("--out", "--out-json", dest="out", default=None)
    s.add_argument("--out-md", default=None)
    s.add_argument("--chart", default=None, help="PNG path (needs matplotlib)")
    a = p.parse_args(argv)
    try:
        if a.cmd == "extract":
            r = extract(a.file, a.heading_style)
            _write(a.out, json.dumps(r, ensure_ascii=False, indent=2))
            if a.out_md:
                _write(a.out_md, md_extract(r))
            summ = {k: v for k, v in r.items() if k not in ("risks", "preamble")}
            summ["preamble_chars"] = r["preamble"]["chars"]
            summ["risks"] = [{"id": x["id"], "category": x["category"], "heading": x["heading"], "words": x["words"]}
                             for x in r["risks"]]
            summ["out"] = os.path.abspath(a.out)
            print(json.dumps(summ, ensure_ascii=False, indent=2))
        elif a.cmd == "diff":
            r = diff(_load_json(a.prior), _load_json(a.current), a.match_min, a.minor_min, a.unchanged_min, a.sentence_min,
                     a.heading_match_min)
            text = json.dumps(r, ensure_ascii=False, indent=2)
            if a.out:
                _write(a.out, text)
            if a.out_md:
                _write(a.out_md, md_diff(r))
            print(text)
        else:
            r = scenario(_load_json(a.input))
            if a.chart:
                r["chart"] = chart_scenario(r, a.chart)
            text = json.dumps(r, ensure_ascii=False, indent=2)
            if a.out:
                _write(a.out, text)
            if a.out_md:
                _write(a.out_md, md_scenario(r))
            print(text)
    except InputError as ex:
        print(f"error: {ex}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
