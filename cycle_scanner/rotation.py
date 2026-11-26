"""Market-implied phase: which sectors and asset classes are actually leading.

Relative strength = blend of 3- and 6-month total return (vs SPY for sectors).
For each phase we compare the average RS percentile of the sectors/assets that
historically lead in that phase against those that historically lag.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import ASSET_ETFS, BENCHMARK, PHASE_ASSETS, PHASE_SECTORS, PHASES, SECTOR_ETFS


def _ret(px: pd.DataFrame, days: int) -> pd.Series:
    return px.iloc[-1] / px.iloc[-1 - days] - 1


def relative_strength(px: pd.DataFrame, tickers: list[str], vs: str | None) -> pd.DataFrame:
    cols = [t for t in tickers if t in px.columns]
    p = px[cols + ([vs] if vs and vs not in cols else [])].ffill().dropna(how="all")
    r1, r3, r6, r12 = (_ret(p, d) for d in (21, 63, 126, 252))
    df = pd.DataFrame({"1m": r1, "3m": r3, "6m": r6, "12m": r12}).loc[cols]
    if vs:
        rel3 = r3[cols] - r3[vs]
        rel6 = r6[cols] - r6[vs]
    else:
        rel3, rel6 = r3[cols], r6[cols]
    df["rs"] = 0.5 * rel3 + 0.5 * rel6
    df["rs_pct"] = df["rs"].rank(pct=True)
    # momentum of RS: is leadership improving over the last month?
    df["rs_trend"] = (r1[cols] - (r1[vs] if vs else 0))
    return df.sort_values("rs", ascending=False)


def _phase_scores(rs: pd.DataFrame, playbook: dict) -> dict:
    out = {}
    for ph in PHASES:
        lead = [t for t in playbook[ph]["lead"] if t in rs.index]
        lag = [t for t in playbook[ph]["lag"] if t in rs.index]
        lead_s = rs.loc[lead, "rs_pct"].mean() if lead else 0.5
        lag_s = rs.loc[lag, "rs_pct"].mean() if lag else 0.5
        out[ph] = float(lead_s - lag_s)  # in [-1, 1]
    return out


def _softmax(d: dict, temp: float = 0.25) -> dict:
    v = np.array(list(d.values())) / temp
    e = np.exp(v - v.max())
    return dict(zip(d.keys(), e / e.sum()))


def assess(px: pd.DataFrame, sector_weight: float = 0.7):
    sectors = relative_strength(px, list(SECTOR_ETFS), BENCHMARK)
    sectors["name"] = sectors.index.map(SECTOR_ETFS)
    assets = relative_strength(px, list(ASSET_ETFS), None)
    assets["name"] = assets.index.map(ASSET_ETFS)
    s_sc = _phase_scores(sectors, PHASE_SECTORS)
    a_sc = _phase_scores(assets, PHASE_ASSETS)
    combined = {p: sector_weight * s_sc[p] + (1 - sector_weight) * a_sc[p] for p in PHASES}
    return _softmax(combined), combined, sectors, assets
