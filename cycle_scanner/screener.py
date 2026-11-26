"""Quality-but-beaten-down screener.

1. Price filter: at least `min_drawdown` below the 52-week high.
2. Hard quality gates: profitable, positive free cash flow, decent ROE, sane leverage
   and liquidity (leverage/liquidity skipped for financials and REITs).
3. Scores (percentile ranks *within each sector*, so a bank isn't judged on software margins):
   - quality: ROE, operating margin, gross margin, FCF yield, low debt/equity, current ratio
   - beaten:  drawdown, 12m return vs its sector ETF, distance below 200-day average,
              cheapness (forward P/E, EV/EBITDA)
   - phase fit: bonus if the stock's sector tends to lead in the current cycle phase
4. "Falling knife" flags subtract from the score: shrinking revenue, collapsing earnings,
   or price still making fresh lows.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import BALANCE_SHEET_EXEMPT, PHASE_SECTORS, SCREEN, SECTOR_NAME_TO_ETF


def _rsi(s: pd.Series, n: int = 14) -> float:
    d = s.diff().dropna()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    rs = up.iloc[-1] / dn.iloc[-1] if dn.iloc[-1] > 0 else np.inf
    return float(100 - 100 / (1 + rs))


def price_metrics(px: pd.DataFrame, tickers: list[str], sector_etf: dict) -> pd.DataFrame:
    rows = []
    etf_ret12 = {}
    for etf in set(sector_etf.values()):
        if etf in px.columns:
            s = px[etf].dropna()
            etf_ret12[etf] = s.iloc[-1] / s.iloc[-min(252, len(s) - 1) - 1] - 1
    for t in tickers:
        if t not in px.columns:
            continue
        s = px[t].dropna()
        if len(s) < 210:
            continue
        last = s.iloc[-1]
        win = s.iloc[-252:]
        r12 = last / s.iloc[-min(252, len(s) - 1) - 1] - 1
        rows.append({
            "ticker": t,
            "price": last,
            "drawdown": last / win.max() - 1,
            "ret_6m": last / s.iloc[-127] - 1,
            "ret_12m": r12,
            "vs_sector_12m": r12 - etf_ret12.get(sector_etf.get(t), 0.0),
            "dist_200dma": last / s.iloc[-200:].mean() - 1,
            "off_20d_low": last / s.iloc[-20:].min() - 1,
            "rsi14": _rsi(s.iloc[-120:]),
        })
    return pd.DataFrame(rows).set_index("ticker")


def _sector_pct(df: pd.DataFrame, col: str, higher_is_better: bool) -> pd.Series:
    x = df[col] if higher_is_better else -df[col]
    by_sector = x.groupby(df["etf"]).rank(pct=True)
    universe = x.rank(pct=True)
    counts = df.groupby("etf")["etf"].transform("count")
    out = by_sector.where(counts >= 5, universe)
    return out.fillna(0.5)  # missing data -> neutral


def screen(universe: pd.DataFrame, px: pd.DataFrame, fundamentals: pd.DataFrame, phase: str,
           opts: dict | None = None) -> tuple[pd.DataFrame, dict]:
    o = {**SCREEN, **(opts or {})}
    u = universe.set_index("ticker")
    etf = u["sector"].map(SECTOR_NAME_TO_ETF)
    # fall back to Yahoo's sector label where the universe file had none
    if "sector" in fundamentals:
        etf = etf.fillna(fundamentals["sector"].map(SECTOR_NAME_TO_ETF))
    pm = price_metrics(px, list(u.index), etf.to_dict())
    df = pm.join(fundamentals, how="inner").join(u[["name", "sector"]].rename(columns={"sector": "gics"}), how="left")
    df["etf"] = etf.reindex(df.index)
    df["fcf_yield"] = df["freeCashflow"] / df["marketCap"]
    stats = {"universe": len(u), "priced": len(pm)}

    # --- price gate
    df = df[df["drawdown"] <= -o["min_drawdown"]]
    stats["beaten_down"] = len(df)

    # --- quality gates
    exempt = df["etf"].isin(BALANCE_SHEET_EXEMPT)
    gate = (
        (df["marketCap"].fillna(0) >= o["min_market_cap"])
        & (df["freeCashflow"].fillna(-1) > 0)
        & (df["operatingMargins"].fillna(-1) > 0)
        & (df["returnOnEquity"].fillna(-1) >= o["min_roe"])
        & (exempt | df["debtToEquity"].isna() | (df["debtToEquity"] <= o["max_debt_to_equity"]))
        & (exempt | df["currentRatio"].isna() | (df["currentRatio"] >= o["min_current_ratio"]))
    )
    # Financials often lack FCF/op-margin in Yahoo data; let ROE + profit margin carry them.
    fin_gate = exempt & (df["returnOnEquity"].fillna(-1) >= o["min_roe"]) & (df["profitMargins"].fillna(-1) > 0) \
        & (df["marketCap"].fillna(0) >= o["min_market_cap"])
    df = df[gate | fin_gate].copy()
    stats["passed_quality"] = len(df)
    if df.empty:
        return df, stats

    # --- scores
    q_parts = [
        _sector_pct(df, "returnOnEquity", True),
        _sector_pct(df, "operatingMargins", True),
        _sector_pct(df, "grossMargins", True),
        _sector_pct(df, "fcf_yield", True),
        _sector_pct(df, "debtToEquity", False),
        _sector_pct(df, "currentRatio", True),
    ]
    df["quality"] = pd.concat(q_parts, axis=1).mean(axis=1)

    df["fwd_pe_pos"] = df["forwardPE"].where(df["forwardPE"] > 0)
    df["ev_ebitda_pos"] = df["enterpriseToEbitda"].where(df["enterpriseToEbitda"] > 0)
    b_parts = [
        _sector_pct(df, "drawdown", False),
        _sector_pct(df, "vs_sector_12m", False),
        _sector_pct(df, "dist_200dma", False),
        _sector_pct(df, "fwd_pe_pos", False),
        _sector_pct(df, "ev_ebitda_pos", False),
    ]
    df["beaten"] = pd.concat(b_parts, axis=1).mean(axis=1)

    lead, lag = PHASE_SECTORS[phase]["lead"], PHASE_SECTORS[phase]["lag"]
    df["phase_fit"] = np.where(df["etf"].isin(lead), 1.0, np.where(df["etf"].isin(lag), 0.0, 0.5))

    flags = pd.DataFrame(index=df.index)
    flags["shrinking revenue"] = df["revenueGrowth"] < -0.05
    flags["earnings collapsing"] = df["earningsGrowth"] < -0.30
    flags["still making lows"] = (df["off_20d_low"] < 0.02) & (df["dist_200dma"] < -0.15)
    df["flags"] = flags.apply(lambda r: ", ".join(c for c in flags.columns if r[c]), axis=1)
    n_flags = flags.sum(axis=1)

    df["score"] = (o["w_quality"] * df["quality"] + o["w_beaten"] * df["beaten"]
                   + o["w_phase_fit"] * df["phase_fit"] - o["knife_penalty"] * n_flags)
    return df.sort_values("score", ascending=False), stats
