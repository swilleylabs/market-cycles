"""Macro read of the business cycle.

Each indicator casts weighted "votes" for one or more phases using simple, transparent
rules. Votes are summed and normalized into a probability per phase. Every rule is
spelled out here so you can see (and argue with) exactly why the model says what it says.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .config import FRED_SERIES, PHASES


@dataclass
class Signal:
    key: str
    label: str
    value: str
    reading: str
    votes: dict = field(default_factory=dict)
    as_of: str = ""


def _ago(s: pd.Series, months: int) -> float:
    """Value of series `months` before its last observation."""
    return float(s.asof(s.index[-1] - pd.DateOffset(months=months)))


def _yoy(s: pd.Series) -> pd.Series:
    m = s.resample("MS").last().dropna()
    return (m / m.shift(12) - 1) * 100


def _date(s: pd.Series) -> str:
    return s.index[-1].strftime("%Y-%m-%d")


def yield_curve(s: pd.Series) -> Signal:
    lvl = float(s.iloc[-1])
    chg6 = lvl - _ago(s, 6)
    recent = s[s.index >= s.index[-1] - pd.DateOffset(months=24)]
    was_inverted = bool((recent < 0).any())
    if lvl < 0:
        v, r = {"Late": 1.5}, "Inverted - classic late-cycle warning"
    elif was_inverted and chg6 > 0.25:
        v, r = {"Recession": 1.0, "Early": 0.75}, "Re-steepening after an inversion - historically around the turn to recession/recovery"
    elif lvl > 1.0:
        v, r = {"Early": 0.75, "Mid": 1.0}, "Steep and positive - expansionary"
    else:
        v, r = {"Mid": 0.5, "Late": 0.75}, "Flat - mid-to-late cycle"
    return Signal("T10Y3M", "Yield curve (10y-3m)", f"{lvl:+.2f}% (6m chg {chg6:+.2f})", r, v, _date(s))


def unemployment(s: pd.Series) -> Signal:
    u3 = s.rolling(3).mean().dropna()
    sahm = float(u3.iloc[-1] - u3.iloc[-13:-1].min())
    off_peak = float(u3.iloc[-13:-1].max() - u3.iloc[-1])
    lvl = float(s.iloc[-1])
    if sahm >= 0.5:
        v, r = {"Recession": 2.0}, "Sahm rule triggered - unemployment rising fast"
    elif sahm >= 0.3:
        v, r = {"Late": 1.0, "Recession": 0.75}, "Unemployment drifting up - labor market cooling"
    elif off_peak >= 0.3:
        v, r = {"Early": 1.5}, "Unemployment falling from a peak - recovery"
    else:
        v, r = {"Mid": 1.0, "Late": 0.25}, "Low and stable"
    return Signal("UNRATE", "Unemployment (Sahm gap)", f"{lvl:.1f}% (gap {sahm:+.2f})", r, v, _date(s))


def claims(s: pd.Series) -> Signal:
    a13 = float(s.iloc[-13:].mean())
    a52 = float(s.iloc[-52:].mean())
    pct = (a13 / a52 - 1) * 100
    peak_recent = float(s.iloc[-26:].max())
    if pct > 15:
        v, r = {"Recession": 1.5}, "Claims surging"
    elif pct > 5:
        v, r = {"Late": 1.0, "Recession": 0.5}, "Claims trending higher"
    elif pct < -5 and peak_recent > a52 * 1.15:
        v, r = {"Early": 1.0}, "Claims falling after a spike"
    else:
        v, r = {"Mid": 1.0, "Late": 0.25}, "Claims steady"
    return Signal("ICSA", "Initial jobless claims", f"{a13/1000:.0f}k 13wk avg ({pct:+.1f}% vs 52wk)", r, v, _date(s))


def industrial_production(s: pd.Series) -> Signal:
    y = _yoy(s).dropna()
    yoy = float(y.iloc[-1])
    mom = yoy - float(y.iloc[-7])
    if yoy < 0 and mom < 0:
        v, r = {"Recession": 1.5}, "Contracting and worsening"
    elif yoy < 0:
        v, r = {"Early": 1.5}, "Contracting but improving - bottoming"
    elif mom > 0:
        v, r = {"Early": 0.5, "Mid": 1.0}, "Growing and accelerating"
    else:
        v, r = {"Late": 1.0, "Mid": 0.25}, "Growing but decelerating"
    return Signal("INDPRO", "Industrial production", f"{yoy:+.1f}% y/y (6m momentum {mom:+.1f})", r, v, _date(s))


def permits(s: pd.Series) -> Signal:
    yoy = float(_yoy(s).dropna().iloc[-1])
    if yoy > 10:
        v, r = {"Early": 1.0, "Mid": 0.25}, "Housing turning up strongly (leading)"
    elif yoy > 0:
        v, r = {"Mid": 0.75}, "Housing modestly positive"
    elif yoy > -10:
        v, r = {"Late": 1.0}, "Housing softening (leading)"
    else:
        v, r = {"Late": 0.5, "Recession": 1.0}, "Housing contracting sharply"
    return Signal("PERMIT", "Building permits", f"{yoy:+.1f}% y/y", r, v, _date(s))


def inflation(s: pd.Series) -> Signal:
    y = _yoy(s).dropna()
    yoy = float(y.iloc[-1])
    chg = yoy - float(y.iloc[-7])
    if yoy > 3 and chg > 0:
        v, r = {"Late": 1.5}, "Elevated and rising"
    elif yoy > 3:
        v, r = {"Late": 0.75, "Recession": 0.5}, "Elevated but cooling"
    elif yoy < 2.5 and chg <= 0:
        v, r = {"Early": 0.75, "Recession": 0.5}, "Low and falling"
    else:
        v, r = {"Mid": 1.0}, "Moderate"
    return Signal("CPIAUCSL", "CPI inflation", f"{yoy:.1f}% y/y (6m chg {chg:+.1f})", r, v, _date(s))


def policy(s: pd.Series) -> Signal:
    lvl = float(s.iloc[-1])
    chg = lvl - _ago(s, 12)
    if chg > 1:
        v, r = {"Late": 1.0, "Mid": 0.5}, "Tightening"
    elif chg < -1.5:
        v, r = {"Recession": 1.0, "Early": 1.0}, "Cutting aggressively"
    elif chg < -0.25:
        v, r = {"Mid": 0.5, "Late": 0.5, "Early": 0.25}, "Easing gradually"
    else:
        v, r = {"Mid": 0.75}, "On hold"
    return Signal("FEDFUNDS", "Fed funds rate", f"{lvl:.2f}% (12m chg {chg:+.2f})", r, v, _date(s))


def credit(s: pd.Series) -> Signal:
    lvl = float(s.iloc[-1])
    chg = lvl - _ago(s, 6)
    if lvl > 6 or chg > 1.5:
        v, r = {"Recession": 1.5}, "Credit stress"
    elif chg < -1 and _ago(s, 6) > 5:
        v, r = {"Early": 1.5}, "Spreads collapsing from stressed levels - recovery"
    elif chg > 0.5:
        v, r = {"Late": 1.0}, "Spreads widening"
    elif lvl < 4:
        v, r = {"Mid": 1.0, "Late": 0.5}, "Spreads tight - risk appetite strong"
    else:
        v, r = {"Mid": 0.75}, "Spreads normal"
    return Signal("BAMLH0A0HYM2", "High-yield spread", f"{lvl:.2f}% (6m chg {chg:+.2f})", r, v, _date(s))


def sentiment(s: pd.Series) -> Signal:
    lvl = float(s.iloc[-1])
    chg = lvl - _ago(s, 12)
    if lvl < 70 and chg > 5:
        v, r = {"Early": 1.0}, "Depressed but recovering"
    elif chg < -10:
        v, r = {"Late": 0.75, "Recession": 0.5}, "Falling sharply"
    elif lvl < 70:
        v, r = {"Late": 0.5, "Recession": 0.5}, "Depressed"
    else:
        v, r = {"Mid": 0.75}, "Healthy"
    return Signal("UMCSENT", "Consumer sentiment", f"{lvl:.1f} (12m chg {chg:+.1f})", r, v, _date(s))


RULES = {
    "T10Y3M": yield_curve, "UNRATE": unemployment, "ICSA": claims, "INDPRO": industrial_production,
    "PERMIT": permits, "CPIAUCSL": inflation, "FEDFUNDS": policy, "BAMLH0A0HYM2": credit,
    "UMCSENT": sentiment,
}


def assess(provider, log=print) -> tuple[dict, list[Signal]]:
    signals: list[Signal] = []
    for sid in FRED_SERIES:
        try:
            s = provider.fred(sid)
            signals.append(RULES[sid](s))
        except Exception as e:  # keep going if one series fails
            log(f"  ! {sid}: {e}")
    totals = {p: 0.0 for p in PHASES}
    for sig in signals:
        for p, w in sig.votes.items():
            totals[p] += w
    z = sum(totals.values()) or 1.0
    probs = {p: totals[p] / z for p in PHASES}
    return probs, signals
