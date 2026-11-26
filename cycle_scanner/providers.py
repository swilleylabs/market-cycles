"""Data providers: FRED (macro), Yahoo Finance via yfinance (prices + fundamentals),
Wikipedia (index constituents), and a synthetic DemoProvider for offline runs."""
from __future__ import annotations

import hashlib
import io
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd

from . import config

CACHE_DIR = Path(os.environ.get("CYCLE_SCANNER_CACHE", Path.home() / ".cycle_scanner" / "cache"))
UA = {"User-Agent": "Mozilla/5.0 (cycle-scanner research script)"}


def _seed(s: str) -> int:
    """Stable across processes (unlike built-in hash())."""
    return int(hashlib.md5(s.encode()).hexdigest()[:8], 16)


class Cache:
    def __init__(self, enabled: bool = True, ttl_hours: float = 20):
        self.enabled = enabled
        self.ttl = ttl_hours * 3600
        if enabled:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        return CACHE_DIR / (hashlib.sha1(key.encode()).hexdigest()[:20] + ".pkl")

    def get(self, key: str):
        if not self.enabled:
            return None
        p = self._path(key)
        if p.exists() and time.time() - p.stat().st_mtime < self.ttl:
            try:
                return pd.read_pickle(p)
            except Exception:
                return None
        return None

    def set(self, key: str, value):
        if self.enabled:
            pd.to_pickle(value, self._path(key))
        return value


# ----------------------------------------------------------------------------- live

class LiveProvider:
    """FRED + Yahoo Finance + Wikipedia."""

    name = "live"

    def __init__(self, cache: Cache | None = None, max_workers: int = 6):
        self.cache = cache or Cache()
        self.max_workers = max_workers
        import requests  # noqa: F401  (fail early with a clear error)

    # --- macro
    def fred(self, series_id: str, start: str = "2010-01-01") -> pd.Series:
        key = f"fred:{series_id}:{start}"
        hit = self.cache.get(key)
        if hit is not None:
            return hit
        import requests
        url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}&cosd={start}"
        r = requests.get(url, headers=UA, timeout=30)
        r.raise_for_status()
        df = pd.read_csv(io.StringIO(r.text))
        s = pd.Series(pd.to_numeric(df.iloc[:, 1], errors="coerce").values,
                      index=pd.to_datetime(df.iloc[:, 0]), name=series_id).dropna()
        return self.cache.set(key, s)

    # --- prices
    def prices(self, tickers: list[str], period: str = "2y") -> pd.DataFrame:
        import yfinance as yf
        tickers = sorted(set(tickers))
        key = f"px:{period}:{hashlib.sha1(','.join(tickers).encode()).hexdigest()}"
        hit = self.cache.get(key)
        if hit is not None:
            return hit
        frames = []
        for i in range(0, len(tickers), 100):
            chunk = tickers[i:i + 100]
            df = yf.download(chunk, period=period, auto_adjust=True, progress=False, threads=True)
            if df.empty:
                continue
            close = df["Close"] if isinstance(df.columns, pd.MultiIndex) else df[["Close"]].rename(columns={"Close": chunk[0]})
            frames.append(close)
        out = pd.concat(frames, axis=1) if frames else pd.DataFrame()
        out = out.loc[:, ~out.columns.duplicated()].sort_index()
        return self.cache.set(key, out)

    # --- fundamentals
    def _info_one(self, ticker: str) -> dict:
        key = f"info:{ticker}"
        hit = self.cache.get(key)
        if hit is not None:
            return hit
        import yfinance as yf
        for attempt in range(3):
            try:
                info = yf.Ticker(ticker).info or {}
                row = {f: info.get(f) for f in config.INFO_FIELDS}
                row["ticker"] = ticker
                return self.cache.set(key, row)
            except Exception:
                time.sleep(1.5 * (attempt + 1))
        return {"ticker": ticker}

    def fundamentals(self, tickers: list[str], progress=None) -> pd.DataFrame:
        rows = []
        with ThreadPoolExecutor(max_workers=self.max_workers) as ex:
            futs = {ex.submit(self._info_one, t): t for t in tickers}
            for n, f in enumerate(as_completed(futs), 1):
                rows.append(f.result())
                if progress:
                    progress(n, len(tickers))
        return pd.DataFrame(rows).set_index("ticker")

    # --- universe
    def universe(self, names: list[str]) -> pd.DataFrame:
        pages = {
            "sp500": "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies",
            "sp400": "https://en.wikipedia.org/wiki/List_of_S%26P_400_companies",
            "sp600": "https://en.wikipedia.org/wiki/List_of_S%26P_600_companies",
        }
        out = []
        for name in names:
            key = f"universe:{name}"
            hit = self.cache.get(key)
            if hit is None:
                import requests
                html = requests.get(pages[name], headers=UA, timeout=30).text
                tables = pd.read_html(io.StringIO(html))
                t = next(t for t in tables if "Symbol" in t.columns and any("Sector" in c for c in t.columns))
                sector_col = next(c for c in t.columns if "Sector" in c)
                name_col = "Security" if "Security" in t.columns else ("Company" if "Company" in t.columns else sector_col)
                hit = pd.DataFrame({
                    "ticker": t["Symbol"].astype(str).str.replace(".", "-", regex=False).str.strip(),
                    "name": t[name_col].astype(str),
                    "sector": t[sector_col].astype(str),
                })
                hit = self.cache.set(key, hit)
            out.append(hit.assign(index=name))
        return pd.concat(out).drop_duplicates("ticker").reset_index(drop=True)


# ----------------------------------------------------------------------------- demo

class DemoProvider:
    """Deterministic synthetic data so the whole pipeline can run offline.
    Numbers are fake - use it only to see how the report looks."""

    name = "demo"

    def __init__(self, seed: int = 7):
        self.rng = np.random.default_rng(seed)
        self.end = pd.Timestamp.today().normalize()

    def fred(self, series_id: str, start: str = "2010-01-01") -> pd.Series:
        rng = np.random.default_rng(_seed((series_id)) % 2**32)
        daily = series_id in ("T10Y3M", "BAMLH0A0HYM2")
        weekly = series_id == "ICSA"
        freq = "B" if daily else ("W-SAT" if weekly else "MS")
        idx = pd.date_range(start, self.end, freq=freq)
        n = len(idx)
        t = np.linspace(0, 1, n)
        base = {
            "T10Y3M": 1.5 - 3.0 * np.clip((t - 0.75) * 8, 0, 1) + 1.6 * np.clip((t - 0.92) * 14, 0, 1),
            "UNRATE": 5 - 1.5 * t + 0.5 * np.clip((t - 0.9) * 10, 0, 1),
            "ICSA": 230_000 + 25_000 * np.clip((t - 0.85) * 7, 0, 1),
            "INDPRO": 100 * (1 + 0.15 * t - 0.03 * np.clip((t - 0.9) * 10, 0, 1)),
            "PERMIT": 1400 + 200 * np.sin(t * 9),
            "CPIAUCSL": 230 * (1 + 0.35 * t ** 1.4),
            "FEDFUNDS": np.clip(5.3 * np.clip((t - 0.72) * 6, 0, 1) - 1.2 * np.clip((t - 0.93) * 15, 0, 1), 0.08, None),
            "BAMLH0A0HYM2": 4.0 - 0.8 * t + 0.4 * np.clip((t - 0.95) * 20, 0, 1),
            "UMCSENT": 80 - 15 * np.clip((t - 0.8) * 5, 0, 1),
        }[series_id]
        noise = rng.normal(0, np.std(base) * 0.01 + 1e-6, n)
        return pd.Series(base + noise, index=idx, name=series_id)

    def universe(self, names=None) -> pd.DataFrame:
        sectors = list(config.SECTOR_ETFS.values())
        rows = [{"ticker": f"DMO{i:02d}", "name": f"Demo Corp {i}", "sector": sectors[i % len(sectors)], "index": "demo"}
                for i in range(66)]
        return pd.DataFrame(rows)

    def prices(self, tickers: list[str], period: str = "2y") -> pd.DataFrame:
        idx = pd.bdate_range(end=self.end, periods=504)
        out = {}
        sector_drift = {"XLE": 0.10, "XLP": 0.08, "XLV": 0.06, "XLU": 0.09, "XLB": 0.04, "XLK": -0.05,
                        "XLY": -0.08, "XLF": 0.01, "XLI": 0.0, "XLRE": -0.03, "XLC": -0.02,
                        "SPY": 0.03, "TLT": -0.02, "IEF": 0.01, "BIL": 0.045, "DBC": 0.08, "GLD": 0.12,
                        "HYG": 0.02, "LQD": 0.0}
        for tk in tickers:
            rng = np.random.default_rng(_seed((tk)) % 2**32)
            mu = sector_drift.get(tk, rng.normal(0.02, 0.25))
            vol = 0.01 if tk == "BIL" else (0.15 if tk in sector_drift else rng.uniform(0.2, 0.45))
            r = rng.normal(mu / 252, vol / np.sqrt(252), len(idx))
            out[tk] = 50 * np.exp(np.cumsum(r))
        return pd.DataFrame(out, index=idx)

    def fundamentals(self, tickers: list[str], progress=None) -> pd.DataFrame:
        rows = []
        for tk in tickers:
            rng = np.random.default_rng(_seed((tk + "f")) % 2**32)
            mcap = float(np.exp(rng.uniform(np.log(1e9), np.log(4e11))))
            rows.append({
                "ticker": tk, "shortName": f"Demo {tk}", "marketCap": mcap,
                "returnOnEquity": rng.normal(0.16, 0.12), "returnOnAssets": rng.normal(0.07, 0.05),
                "grossMargins": rng.uniform(0.2, 0.7), "operatingMargins": rng.normal(0.15, 0.1),
                "profitMargins": rng.normal(0.1, 0.08), "debtToEquity": abs(rng.normal(80, 70)),
                "currentRatio": abs(rng.normal(1.6, 0.6)), "freeCashflow": mcap * rng.normal(0.05, 0.04),
                "revenueGrowth": rng.normal(0.05, 0.1), "earningsGrowth": rng.normal(0.05, 0.25),
                "trailingPE": abs(rng.normal(20, 8)), "forwardPE": abs(rng.normal(17, 6)),
                "priceToBook": abs(rng.normal(3, 2)), "enterpriseToEbitda": abs(rng.normal(12, 5)),
                "dividendYield": abs(rng.normal(1.5, 1.0)),
            })
        return pd.DataFrame(rows).set_index("ticker")
