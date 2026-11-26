"""Command-line entry point:  python -m cycle_scanner --help"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

from . import config, macro, report, rotation, screener
from .providers import Cache, DemoProvider, LiveProvider


def run(args) -> dict:
    log = (lambda *a, **k: None) if args.quiet else (lambda *a, **k: print(*a, **k, file=sys.stderr))
    prov = DemoProvider() if args.demo else LiveProvider(Cache(enabled=not args.no_cache), max_workers=args.workers)

    log("1/4 macro data (FRED)…")
    macro_probs, signals = macro.assess(prov, log)

    log("2/4 sector & asset ETF prices…")
    etfs = list(config.SECTOR_ETFS) + list(config.ASSET_ETFS)
    px_etf = prov.prices(etfs, period="2y")
    market_probs, _, sectors, assets = rotation.assess(px_etf)

    w = args.macro_weight
    final = {p: w * macro_probs[p] + (1 - w) * market_probs[p] for p in config.PHASES}
    phase = args.phase or max(final, key=final.get)

    res = dict(phase=phase, final_probs=final, macro_probs=macro_probs, market_probs=market_probs,
               signals=signals, sectors=sectors, assets=assets, macro_weight=w, demo=args.demo,
               generated=datetime.now().strftime("%Y-%m-%d %H:%M"), top=args.top, min_drawdown=args.min_drawdown)

    if not args.phase_only:
        if args.tickers:
            tk = [t.strip().upper() for t in Path(args.tickers).read_text().replace(",", "\n").splitlines() if t.strip()]
            uni = pd.DataFrame({"ticker": tk, "name": None, "sector": None})
        else:
            uni = prov.universe(args.universe.split(","))
        log(f"3/4 prices for {len(uni)} stocks…")
        px = prov.prices(list(uni["ticker"]) + list(config.SECTOR_ETFS), period="2y")
        # only pull fundamentals for names that already pass the price gate (saves many slow calls)
        pm = screener.price_metrics(px, list(uni["ticker"]), {})
        candidates = list(pm.index[pm["drawdown"] <= -args.min_drawdown])
        log(f"4/4 fundamentals for {len(candidates)} beaten-down names…")
        prog = None if args.quiet else (lambda n, N: print(f"\r    {n}/{N}", end="", file=sys.stderr))
        fund = prov.fundamentals(candidates, progress=prog) if candidates else pd.DataFrame()
        log("")
        if uni["sector"].isna().all() and "sector" in fund:
            uni = uni.set_index("ticker").assign(sector=fund["sector"], name=fund.get("shortName")).reset_index()
        picks, stats = screener.screen(uni, px, fund, phase, {"min_drawdown": args.min_drawdown}) if len(fund) \
            else (pd.DataFrame(), {"universe": len(uni), "priced": len(pm), "beaten_down": 0, "passed_quality": 0})
        res["picks"], res["screen_stats"] = picks, stats
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(prog="cycle_scanner", description="Estimate the business-cycle phase and screen for quality stocks that have sold off.")
    ap.add_argument("--demo", action="store_true", help="run offline on synthetic data")
    ap.add_argument("--universe", default="sp500", help="comma list of sp500,sp400,sp600 (default sp500)")
    ap.add_argument("--tickers", help="file of tickers (one per line or comma separated) instead of an index")
    ap.add_argument("--top", type=int, default=30, help="rows in the picks table")
    ap.add_argument("--min-drawdown", type=float, default=config.SCREEN["min_drawdown"], help="minimum drop from 52w high, e.g. 0.25")
    ap.add_argument("--macro-weight", type=float, default=config.DEFAULT_MACRO_WEIGHT, help="0-1 weight on macro vs market rotation")
    ap.add_argument("--phase", choices=config.PHASES, help="override the detected phase for the screener's phase-fit score")
    ap.add_argument("--phase-only", action="store_true", help="skip the stock screener")
    ap.add_argument("--out", default="cycle_report.html", help="HTML report path")
    ap.add_argument("--csv", help="also write the full screen to this CSV")
    ap.add_argument("--workers", type=int, default=6, help="parallel fundamentals requests")
    ap.add_argument("--no-cache", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)

    res = run(args)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(report.build_html(res), encoding="utf-8")
    if args.csv and res.get("picks") is not None:
        res["picks"].to_csv(args.csv)
    print(report.console_summary(res))
    print(f"\nReport: {Path(args.out).resolve()}")


if __name__ == "__main__":
    main()
