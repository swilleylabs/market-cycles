"""Static configuration: phases, sector/asset playbooks, data series, thresholds.

The phase playbook follows the widely used four-phase business-cycle framework
(Early / Mid / Late / Recession). Which sectors and assets historically lead or lag
in each phase is a tendency, not a law - tune these lists to your own view.
"""

PHASES = ["Early", "Mid", "Late", "Recession"]

PHASE_DESCRIPTIONS = {
    "Early": "Recovery: growth re-accelerating off a low, policy easy, credit spreads tightening from wide levels.",
    "Mid": "Expansion: growth positive and steady, inflation contained, policy roughly neutral.",
    "Late": "Overheating: growth slowing from a high level, inflation and rates elevated, curve flat/inverted.",
    "Recession": "Contraction: output and jobs falling, credit stress, central bank easing.",
}

BENCHMARK = "SPY"

SECTOR_ETFS = {
    "XLK": "Information Technology",
    "XLC": "Communication Services",
    "XLY": "Consumer Discretionary",
    "XLP": "Consumer Staples",
    "XLE": "Energy",
    "XLF": "Financials",
    "XLV": "Health Care",
    "XLI": "Industrials",
    "XLB": "Materials",
    "XLRE": "Real Estate",
    "XLU": "Utilities",
}

# Map both GICS names (Wikipedia) and Yahoo names (yfinance .info["sector"]) to an ETF.
SECTOR_NAME_TO_ETF = {
    "Information Technology": "XLK", "Technology": "XLK",
    "Communication Services": "XLC",
    "Consumer Discretionary": "XLY", "Consumer Cyclical": "XLY",
    "Consumer Staples": "XLP", "Consumer Defensive": "XLP",
    "Energy": "XLE",
    "Financials": "XLF", "Financial Services": "XLF",
    "Health Care": "XLV", "Healthcare": "XLV",
    "Industrials": "XLI",
    "Materials": "XLB", "Basic Materials": "XLB",
    "Real Estate": "XLRE",
    "Utilities": "XLU",
}

# Sectors where leverage / current-ratio metrics are not meaningful.
BALANCE_SHEET_EXEMPT = {"XLF", "XLRE"}

ASSET_ETFS = {
    "SPY": "US stocks",
    "TLT": "Long Treasuries",
    "IEF": "7-10y Treasuries",
    "BIL": "Cash (T-bills)",
    "DBC": "Commodities",
    "GLD": "Gold",
    "HYG": "High-yield credit",
    "LQD": "Investment-grade credit",
}

PHASE_SECTORS = {
    "Early": {"lead": ["XLY", "XLF", "XLRE", "XLI", "XLK", "XLB"], "lag": ["XLU", "XLP", "XLV", "XLE"]},
    "Mid": {"lead": ["XLK", "XLC", "XLI"], "lag": ["XLB", "XLU"]},
    "Late": {"lead": ["XLE", "XLB", "XLP", "XLV", "XLU"], "lag": ["XLK", "XLY"]},
    "Recession": {"lead": ["XLP", "XLU", "XLV"], "lag": ["XLI", "XLK", "XLRE", "XLF", "XLY"]},
}

PHASE_ASSETS = {
    "Early": {"lead": ["SPY", "HYG"], "lag": ["BIL", "TLT", "GLD"]},
    "Mid": {"lead": ["SPY", "HYG"], "lag": ["BIL", "GLD"]},
    "Late": {"lead": ["DBC", "GLD", "BIL"], "lag": ["TLT", "IEF", "LQD"]},
    "Recession": {"lead": ["TLT", "IEF", "GLD", "BIL"], "lag": ["SPY", "HYG", "DBC"]},
}

# FRED series (pulled from the public fredgraph.csv endpoint - no API key needed).
FRED_SERIES = {
    "T10Y3M": "10y minus 3m Treasury spread (%)",
    "UNRATE": "Unemployment rate (%)",
    "ICSA": "Initial jobless claims",
    "INDPRO": "Industrial production index",
    "PERMIT": "Building permits",
    "CPIAUCSL": "CPI (all items)",
    "FEDFUNDS": "Effective fed funds rate (%)",
    "BAMLH0A0HYM2": "High-yield OAS (%)",
    "UMCSENT": "UMich consumer sentiment",
}

# Weight of macro data vs. market-implied rotation in the final phase estimate.
DEFAULT_MACRO_WEIGHT = 0.6

# Screener defaults
SCREEN = {
    "min_market_cap": 2e9,
    "min_drawdown": 0.20,        # at least 20% below 52-week high
    "min_roe": 0.10,
    "max_debt_to_equity": 150,   # yfinance reports D/E in percent (150 = 1.5x)
    "min_current_ratio": 1.0,
    "w_quality": 0.45,
    "w_beaten": 0.45,
    "w_phase_fit": 0.10,
    "knife_penalty": 0.08,
}

INFO_FIELDS = [
    "shortName", "sector", "industry", "marketCap", "returnOnEquity", "returnOnAssets",
    "grossMargins", "operatingMargins", "profitMargins", "debtToEquity", "currentRatio",
    "freeCashflow", "operatingCashflow", "totalCash", "totalDebt", "revenueGrowth",
    "earningsGrowth", "trailingPE", "forwardPE", "priceToBook", "enterpriseToEbitda",
    "dividendYield",
]
