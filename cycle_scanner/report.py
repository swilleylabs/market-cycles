"""Self-contained HTML report (no external assets) + console summary."""
from __future__ import annotations

import html
from datetime import datetime

import pandas as pd

from .config import PHASE_ASSETS, PHASE_DESCRIPTIONS, PHASE_SECTORS, PHASES
from .seasons import SEASONS, position, wheel_svg

CSS = """
:root{--bg:#fbfaf7;--fg:#1d1d1b;--mut:#6b6a65;--line:#e4e1d8;--acc:#2f5d50;--up:#2f7d4f;--dn:#b3412f;--chip:#efece4}
@media (prefers-color-scheme:dark){:root{--bg:#161614;--fg:#ecebe6;--mut:#9a988f;--line:#2c2b27;--acc:#7fb8a4;--up:#6cc28d;--dn:#e2836f;--chip:#24231f}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:1180px;margin:0 auto;padding:40px 24px 80px}
h1{font-size:28px;margin:0 0 4px;letter-spacing:-.01em}h2{font-size:18px;margin:40px 0 12px;border-bottom:1px solid var(--line);padding-bottom:6px}
.sub{color:var(--mut);margin:0 0 24px}.demo{background:var(--dn);color:#fff;padding:8px 12px;border-radius:6px;margin-bottom:16px;font-weight:600}
.hero{display:grid;grid-template-columns:300px 1fr;gap:36px;align-items:center}.legend{font-size:12.5px;color:var(--mut);display:grid;gap:4px;margin-top:8px;justify-items:center}.legend i{display:inline-block;width:11px;height:11px;border-radius:50%;border:2.5px solid currentColor;vertical-align:-1px;margin-right:5px}.legend i.f{background:currentColor}.season-card{border-left:4px solid;padding:4px 0 4px 14px;margin:14px 0}
.call{font-size:44px;font-weight:700;letter-spacing:-.02em;color:var(--acc);line-height:1.1}
.call small{display:block;font-size:14px;font-weight:500;color:var(--mut);letter-spacing:0;margin-top:6px}
.bars{display:grid;gap:10px}.bar{display:grid;grid-template-columns:130px 1fr 60px;gap:10px;align-items:center;font-size:14px}
.track{height:10px;background:var(--chip);border-radius:5px;overflow:hidden;position:relative}
.fill{height:100%;background:var(--acc);border-radius:5px}.num{color:var(--mut);font-variant-numeric:tabular-nums;text-align:right}
table{width:100%;border-collapse:collapse;font-size:13.5px;font-variant-numeric:tabular-nums}
th{text-align:left;color:var(--mut);font-weight:500;border-bottom:1px solid var(--line);padding:6px 8px;white-space:nowrap}
td{border-bottom:1px solid var(--line);padding:6px 8px;vertical-align:top}td.r,th.r{text-align:right}
.up{color:var(--up)}.dn{color:var(--dn)}.chip{display:inline-block;background:var(--chip);border-radius:4px;padding:1px 6px;font-size:12px;margin-right:4px}
.lead{background:color-mix(in srgb,var(--up) 14%,transparent)}.lag{background:color-mix(in srgb,var(--dn) 10%,transparent)}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:28px}.note{color:var(--mut);font-size:13px}
.flag{color:var(--dn);font-size:12px}
@media(max-width:820px){.hero,.grid2{grid-template-columns:1fr}}
"""


def _pct(x, d=1, signed=True):
    if x is None or pd.isna(x):
        return "–"
    s = f"{x*100:+.{d}f}%" if signed else f"{x*100:.{d}f}%"
    cls = "up" if x > 0 else "dn" if x < 0 else ""
    return f'<span class="{cls}">{s}</span>' if signed else s


def _num(x, fmt="{:.1f}"):
    return "–" if x is None or pd.isna(x) else fmt.format(x)


def _cap(x):
    if x is None or pd.isna(x):
        return "–"
    return f"${x/1e12:.2f}T" if x >= 1e12 else f"${x/1e9:.1f}B"


def _bars(probs: dict) -> str:
    rows = []
    for p in PHASES:
        v = probs.get(p, 0)
        col = SEASONS[p]["color"]
        rows.append(f'<div class="bar"><span>{SEASONS[p]["name"]} <span class="note">· {p}</span></span><div class="track"><div class="fill" style="width:{v*100:.0f}%;background:{col}"></div></div>'
                    f'<span class="num">{v*100:.0f}%</span></div>')
    return '<div class="bars">' + "".join(rows) + "</div>"


def _rs_table(df: pd.DataFrame, phase: str, playbook: dict) -> str:
    lead, lag = set(playbook[phase]["lead"]), set(playbook[phase]["lag"])
    out = ['<table><tr><th>Ticker</th><th>Name</th><th class="r">1m</th><th class="r">3m</th><th class="r">6m</th>'
           '<th class="r">12m</th><th class="r">RS score</th><th>Playbook</th></tr>']
    for t, r in df.iterrows():
        cls = "lead" if t in lead else "lag" if t in lag else ""
        tag = "should lead" if t in lead else "should lag" if t in lag else ""
        out.append(f'<tr class="{cls}"><td><b>{t}</b></td><td>{html.escape(str(r["name"]))}</td>'
                   f'<td class="r">{_pct(r["1m"])}</td><td class="r">{_pct(r["3m"])}</td><td class="r">{_pct(r["6m"])}</td>'
                   f'<td class="r">{_pct(r["12m"])}</td><td class="r">{_pct(r["rs"])}</td><td class="note">{tag}</td></tr>')
    return "".join(out) + "</table>"


def _picks_table(df: pd.DataFrame, top: int) -> str:
    out = ['<table><tr><th>#</th><th>Ticker</th><th>Company</th><th>Sector</th><th class="r">Score</th>'
           '<th class="r">Quality</th><th class="r">Beaten</th><th class="r">Off 52w high</th><th class="r">vs sector 12m</th>'
           '<th class="r">ROE</th><th class="r">Op margin</th><th class="r">FCF yield</th><th class="r">D/E</th>'
           '<th class="r">Fwd P/E</th><th class="r">Mkt cap</th><th>Flags</th></tr>']
    for i, (t, r) in enumerate(df.head(top).iterrows(), 1):
        name = r.get("name") if isinstance(r.get("name"), str) else r.get("shortName", "")
        out.append(
            f'<tr><td class="note">{i}</td><td><b>{t}</b></td><td>{html.escape(str(name or ""))}</td>'
            f'<td><span class="chip">{r.get("etf") or "?"}</span></td><td class="r"><b>{r["score"]:.2f}</b></td>'
            f'<td class="r">{r["quality"]:.2f}</td><td class="r">{r["beaten"]:.2f}</td>'
            f'<td class="r">{_pct(r["drawdown"])}</td><td class="r">{_pct(r["vs_sector_12m"])}</td>'
            f'<td class="r">{_pct(r["returnOnEquity"], 0, False)}</td><td class="r">{_pct(r["operatingMargins"], 0, False)}</td>'
            f'<td class="r">{_pct(r["fcf_yield"], 1, False)}</td><td class="r">{_num(r["debtToEquity"], "{:.0f}")}</td>'
            f'<td class="r">{_num(r["forwardPE"])}</td><td class="r">{_cap(r["marketCap"])}</td>'
            f'<td class="flag">{html.escape(r["flags"] or "")}</td></tr>')
    return "".join(out) + "</table>"


def build_html(res: dict) -> str:
    phase = res["phase"]
    probs = res["final_probs"]
    second = sorted(probs, key=probs.get, reverse=True)[1]
    confidence = probs[phase] - probs[second]
    lean = f"leaning toward <b>{second}</b>" if confidence < 0.12 else "clear lead"
    here = position(probs)
    demo = '<div class="demo">DEMO MODE — all numbers below are synthetic.</div>' if res["demo"] else ""

    sig_rows = "".join(
        f'<tr><td>{html.escape(s.label)}</td><td class="r">{html.escape(s.value)}</td><td>{html.escape(s.reading)}</td>'
        f'<td>{" ".join(f"<span class=chip>{p} +{w:g}</span>" for p, w in s.votes.items())}</td><td class="note" style="white-space:nowrap">{s.as_of}</td></tr>'
        for s in res["signals"])

    lead = ", ".join(PHASE_SECTORS[phase]["lead"])
    picks = res.get("picks")
    picks_html = ""
    if picks is not None:
        st = res["screen_stats"]
        funnel = (f'{st.get("universe", 0)} stocks → {st.get("priced", 0)} with price history → '
                  f'{st.get("beaten_down", 0)} at least {res["min_drawdown"]*100:.0f}% off highs → '
                  f'{st.get("passed_quality", 0)} passed quality gates')
        in_phase = picks[picks["phase_fit"] == 1.0]
        picks_html = (
            f'<h2>Strong financials, beaten-down price</h2><p class="note">{funnel}. Score = 45% quality + 45% beaten-down '
            f'+ 10% phase fit − penalties for falling-knife flags. Quality and valuation ranks are within each sector.</p>'
            + (_picks_table(picks, res["top"]) if len(picks) else "<p>No stocks passed the filters.</p>")
            + (f'<h2>Same list, only sectors that tend to lead in the {phase} phase ({lead})</h2>'
               + _picks_table(in_phase, min(15, res["top"])) if len(in_phase) else ""))

    return f"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{here["label"].capitalize()} · Cycle Scanner — {res["generated"]}</title><style>{CSS}</style></head><body><main>
{demo}<h1>What season is the economy in?</h1><p class="sub">Generated {res["generated"]} · macro weight {res["macro_weight"]:.0%}, market rotation {1-res["macro_weight"]:.0%}</p>
<section class="hero"><div>{wheel_svg(probs, res["macro_probs"], res["market_probs"])}
<div class="legend"><span><i class="f"></i>market says {position(res["market_probs"])["label"]}</span><span><i></i>data says {position(res["macro_probs"])["label"]}</span></div></div>
<div><div class="call" style="color:{here["color"]}">{here["label"].capitalize()}<small>{phase} cycle · {SEASONS[phase]["tagline"]}</small></div>
<div class="season-card" style="border-color:{here["color"]}"><b>Tends to thrive:</b> {SEASONS[phase]["thrives"]}<br><b>Tends to wither:</b> {SEASONS[phase]["withers"]}</div>
<p class="note">{PHASE_DESCRIPTIONS[phase]} Confidence margin {confidence*100:.0f} pts over {SEASONS[second]["name"]} ({second}): {lean}. Next season on the wheel: {SEASONS[PHASES[(PHASES.index(phase)+1)%4]]["name"]}.</p>
<b>Blended</b>{_bars(probs)}</div></section>
<div class="grid2" style="margin-top:28px"><div><b>Macro data says</b>{_bars(res["macro_probs"])}</div>
<div><b>Market rotation says</b>{_bars(res["market_probs"])}</div></div>
<h2>Macro indicators (FRED)</h2><table><tr><th>Indicator</th><th class="r">Reading</th><th>Interpretation</th><th>Votes</th><th>As of</th></tr>{sig_rows}</table>
<h2>Sector rotation vs SPY</h2><p class="note">Highlighted against the playbook for the <b>{phase}</b> phase. RS = average of 3m and 6m return minus SPY.</p>
{_rs_table(res["sectors"], phase, PHASE_SECTORS)}
<h2>Asset-class rotation</h2>{_rs_table(res["assets"], phase, PHASE_ASSETS)}
{picks_html}
<p class="note" style="margin-top:40px">Research tool, not investment advice. Phase rules and sector playbooks are historical tendencies; cycles differ.
Fundamentals come from Yahoo Finance and can be stale or missing. Check filings before acting on anything here.</p>
</main></body></html>"""


def console_summary(res: dict) -> str:
    p = res["final_probs"]
    lines = [f"\nSeason: {position(p)['label'].upper()} ({res['phase']} cycle)   " + "  ".join(f"{k} {v:.0%}" for k, v in p.items())]
    lines.append("  macro:  " + "  ".join(f"{k} {v:.0%}" for k, v in res["macro_probs"].items()))
    lines.append("  market: " + "  ".join(f"{k} {v:.0%}" for k, v in res["market_probs"].items()))
    lines.append("  sector leaders (RS vs SPY): " + ", ".join(res["sectors"].index[:4]))
    if res.get("picks") is not None and len(res["picks"]):
        lines.append("  top picks: " + ", ".join(res["picks"].index[:10]))
    return "\n".join(lines)
