"""Map business-cycle phases onto the four seasons, so a report reads at a glance.

    Early     -> Spring  (new growth: recovery takes root)
    Mid       -> Summer  (full bloom: steady expansion)
    Late      -> Autumn  (harvest: growth peaks, things start to cool)
    Recession -> Winter  (dormant: contraction, stay warm and defensive)

The season is always the highest-probability phase. How far into the season we are
(early / mid / late) comes from which neighbouring phase has more weight: a Late-cycle
call with lots of Recession probability is "late autumn"; with lots of Mid it is "early autumn".
"""
from __future__ import annotations

import math

from .config import PHASES, SECTOR_ETFS

SEASONS = {
    "Early": dict(name="Spring", color="#5f9e4a", tagline="New growth. The recovery is taking root.",
                  thrives="Early cyclicals: consumer discretionary, financials, real estate, industrials, small caps",
                  withers="Defensives such as utilities, staples and health care tend to lag"),
    "Mid": dict(name="Summer", color="#d39a1f", tagline="Full bloom. The expansion is steady and broad.",
                thrives="Growth and quality: technology, communication services, industrials",
                withers="Materials and utilities tend to lag"),
    "Late": dict(name="Autumn", color="#c2602a", tagline="Harvest time. Growth has peaked, inflation runs warm and leaves start to fall.",
                 thrives="Real assets and defensives: energy, materials, staples, health care, utilities, cash",
                 withers="Long-duration growth such as tech and consumer discretionary tends to lag"),
    "Recession": dict(name="Winter", color="#4f7fb0", tagline="Dormant. Output and jobs contract, so stay warm and defensive.",
                      thrives="Staples, utilities, health care, Treasuries, cash",
                      withers="Cyclicals such as industrials, tech, financials and real estate tend to lag"),
}

# Clockwise from 12 o'clock: Spring top-right, Summer bottom-right, Autumn bottom-left, Winter top-left.
CENTER_DEG = {"Early": 45, "Mid": 135, "Late": 225, "Recession": 315}


def position(probs: dict) -> dict:
    """Season, sub-stage (early/mid/late) and wheel angle for a phase-probability dict."""
    phase = max(probs, key=probs.get)
    i = PHASES.index(phase)
    prev_p, next_p = probs[PHASES[i - 1]], probs[PHASES[(i + 1) % 4]]
    denom = probs[phase] + prev_p + next_p or 1.0
    offset = max(-40.0, min(40.0, 45.0 * (next_p - prev_p) / denom * 2))
    stage = "Early" if offset < -12 else "Late" if offset > 12 else "Mid"
    season = SEASONS[phase]["name"]
    toward = SEASONS[PHASES[(i + 1) % 4] if offset > 0 else PHASES[i - 1]]["name"]
    return dict(phase=phase, season=season, stage=stage, label=f"{stage} {season.lower()}",
                angle=(CENTER_DEG[phase] + offset) % 360, offset=offset, toward=toward,
                color=SEASONS[phase]["color"])


def _xy(cx, cy, r, deg):
    a = math.radians(deg - 90)
    return cx + r * math.cos(a), cy + r * math.sin(a)


def _arc(cx, cy, r0, r1, a0, a1):
    p = [_xy(cx, cy, r1, a0), _xy(cx, cy, r1, a1), _xy(cx, cy, r0, a1), _xy(cx, cy, r0, a0)]
    return (f"M{p[0][0]:.1f},{p[0][1]:.1f} A{r1},{r1} 0 0 1 {p[1][0]:.1f},{p[1][1]:.1f} "
            f"L{p[2][0]:.1f},{p[2][1]:.1f} A{r0},{r0} 0 0 0 {p[3][0]:.1f},{p[3][1]:.1f} Z")


def wheel_svg(final: dict, macro: dict | None = None, market: dict | None = None, size: int = 300) -> str:
    c = size / 2
    r1, r0 = c - 24, c - 76
    here = position(final)
    parts = [f'<svg viewBox="0 0 {size} {size}" width="{size}" height="{size}" role="img" '
             f'aria-label="Economic season wheel: {here["label"]}" style="max-width:100%">']
    for ph in PHASES:
        s = SEASONS[ph]
        a = CENTER_DEG[ph]
        active = ph == here["phase"]
        parts.append(f'<path d="{_arc(c, c, r0, r1, a - 44, a + 44)}" fill="{s["color"]}" '
                     f'opacity="{0.9 if active else 0.28}"/>')
        tx, ty = _xy(c, c, (r0 + r1) / 2, a)
        parts.append(f'<text x="{tx:.1f}" y="{ty-4:.1f}" text-anchor="middle" font-size="13" font-weight="600" '
                     f'fill="{"#fff" if active else "currentColor"}">{s["name"]}</text>'
                     f'<text x="{tx:.1f}" y="{ty+11:.1f}" text-anchor="middle" font-size="10" '
                     f'fill="{"#fff" if active else "currentColor"}" opacity="0.85">{ph}</text>')
    def marker(probs, r, fill, stroke, label):
        p = position(probs)
        x, y = _xy(c, c, r, p["angle"])
        return (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="6.5" fill="{fill}" stroke="{stroke}" stroke-width="2.5">'
                f'<title>{label}: {p["label"]}</title></circle>')

    if macro:
        parts.append(marker(macro, r1 + 13, "var(--bg, #fff)", "currentColor", "Macro data"))
    if market:
        parts.append(marker(market, r1 + 13, "currentColor", "currentColor", "Market rotation"))
    # main hand
    hx, hy = _xy(c, c, r0 - 8, here["angle"])
    parts.append(f'<line x1="{c}" y1="{c}" x2="{hx:.1f}" y2="{hy:.1f}" stroke="currentColor" stroke-width="3" stroke-linecap="round"/>'
                 f'<circle cx="{c}" cy="{c}" r="6" fill="currentColor"/>'
                 f'<circle cx="{hx:.1f}" cy="{hy:.1f}" r="5" fill="{here["color"]}" stroke="currentColor" stroke-width="2"/>')
    parts.append("</svg>")
    return "".join(parts)
