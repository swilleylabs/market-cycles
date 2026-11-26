# cycle-scanner

Estimates where the US economy is in the business cycle (Early / Mid / Late / Recession),
checks whether sector and asset-class leadership agrees, then screens for **financially strong
companies whose stock has been beaten down**, giving extra credit to sectors that tend to lead in
the current phase.

Output: a self-contained HTML report, a console summary, and an optional CSV of the full screen.

## Quick start

```bash
pip install -r requirements.txt
python -m cycle_scanner --demo                 # offline, synthetic data: see what the report looks like
python -m cycle_scanner --phase-only           # cycle read only (~10 s)
python -m cycle_scanner                        # S&P 500 screen (first run is a few minutes, then cached)
python -m cycle_scanner --universe sp500,sp400,sp600 --min-drawdown 0.30 --csv screen.csv
python -m cycle_scanner --tickers my_watchlist.txt
```

Data is free and needs no API keys: FRED (`fredgraph.csv`), Yahoo Finance via `yfinance`, and
index lists from Wikipedia. Responses are cached for 20 hours in `~/.cycle_scanner/cache`
(`--no-cache` to bypass).

## How it works

### 1. Macro read (60% by default, `--macro-weight`)
Nine FRED series each vote for phases using plain if/else rules in `macro.py`:

| Indicator | What it captures |
|---|---|
| 10y–3m curve (T10Y3M) | inversion → Late; re-steepening after inversion → turn |
| Unemployment, Sahm gap (UNRATE) | ≥0.5 → Recession; falling off a peak → Early |
| Initial claims 13wk vs 52wk (ICSA) | early labor-market stress |
| Industrial production y/y + momentum (INDPRO) | level × direction → all four phases |
| Building permits y/y (PERMIT) | leading housing signal |
| CPI y/y + direction (CPIAUCSL) | hot and rising → Late |
| Fed funds 12m change (FEDFUNDS) | tightening vs. cutting |
| High-yield spread (BAMLH0A0HYM2) | credit stress / risk appetite |
| Consumer sentiment (UMCSENT) | depressed-and-recovering → Early |

The report shows every reading, the interpretation and the votes, so you can see why it reached its call.

### 2. Market-implied read (40%)
Relative strength (avg of 3m and 6m return vs SPY) for the 11 SPDR sector ETFs, plus an asset-class
panel (SPY, TLT, IEF, BIL, DBC, GLD, HYG, LQD). For each phase: average RS percentile of the
sectors/assets that *should* lead minus those that *should* lag (`PHASE_SECTORS` / `PHASE_ASSETS`
in `config.py`). Softmax turns that into probabilities. When macro and market disagree, the
report shows it. That disagreement is often the most useful thing in it.

### 3. Screener
1. **Price gate**: ≥20% below the 52-week high (`--min-drawdown`). Fundamentals are only fetched for
   names that pass, which keeps runs fast.
2. **Quality gates**: market cap ≥ $2B, FCF > 0, operating margin > 0, ROE ≥ 10%, D/E ≤ 1.5x,
   current ratio ≥ 1 (leverage/liquidity skipped for financials & REITs).
3. **Scores** (percentile ranks *within sector*):
   - quality: ROE, operating margin, gross margin, FCF yield, low D/E, current ratio
   - beaten-down: drawdown, 12m return vs own sector ETF, distance below 200-DMA, forward P/E, EV/EBITDA
   - phase fit: 1 if the sector tends to lead in the detected phase, 0.5 neutral, 0 if it tends to lag
4. **Falling-knife flags** (each −0.08): revenue shrinking >5%, earnings down >30%, still at
   20-day lows while >15% under the 200-DMA.

`score = 0.45·quality + 0.45·beaten + 0.10·phase_fit − penalties`. Weights and thresholds live in `config.SCREEN`.

## Tuning ideas
- Use `--phase Late` to override the detected phase and see picks for another view.
- Edit the playbooks in `config.py` if you disagree with the textbook sector mapping.
- Run it weekly and diff the phase probabilities. A shift in the probabilities can matter more than the top call.

## Caveats
Yahoo fundamentals can be stale, missing or inconsistent (especially for banks/REITs). Phase rules are
historical tendencies, and cycles don't repeat cleanly. This is a research tool, not investment advice.
