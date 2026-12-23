 # Demo ETF Analyzer

A modular Streamlit demo for analyzing curated equity index ETFs, powered by a **Polars-first** analytics engine.
**Educational use only - not investment advice.**

## Quick Start

```bash
pip install -r requirements.txt
streamlit run app.py
```



## Curated Equity Index ETFs

The catalog focuses exclusively on major US and international equity index benchmarks across three categories:

- **US Broad Market**: `SPY`, `QQQ`, `DIA`, `OEF`, `MDY`, `IWM`, `RSP`
- **US GICS Sectors**: `XLK`, `XLF`, `XLV`, `XLY`, `XLC`, `XLI`, `XLP`, `XLE`, `XLU`, `XLRE`, `XLB`
- **International & Emerging Markets**: `EFA`, `EEM`, `EZU`, `EWJ`, `EWU`

## Polars-First Architecture

All tabular data, time-series alignments, performance/risk metrics, and constituent contribution calculations use `polars.DataFrame` and NumPy internally with zero `pandas` dependencies in `core/`, `calcs.py`, `catalog.py`, `view.py`, and `constituents_charts.py`.

## Structure

```
app.py                              # Entry point: page config + horizontal tabs
.streamlit/config.toml              # Dark/light theme configuration
core/
  session.py                        # Centralized st.session_state helpers
  theme.py                          # Shared colour palette + Plotly templates
tabs/
  welcome/view.py                   # Intro, 2-step guide + disclaimer
  analyzer/
    catalog.py                      # Curated equity index ETF metadata
    holdings.py                     # Live SPDR/iShares/Invesco parsers + yf fallback
    prices.py                       # Batched yfinance price downloads + FX conversion
    calcs.py                        # Pure Polars/NumPy metrics & contribution math
    constituents_charts.py          # Diverging bar chart, treemap, risk/return scatter
    view.py                         # Unified 3-section ETF Analyzer UI
tests/
  test_calcs.py                     # Unit tests for metrics & attribution math
  test_holdings_parsers.py          # Unit tests for issuer parsers & ticker mapping
```

### Methodology Notes

- **Constituent Value Contribution**: Computed as static-weight single-period contribution $C_i = w_i \times R_i$ (reported in `%` and `bps`). Any gap between $\sum C_i$ and the ETF's actual period return is shown transparently as **Remaining Holdings, Weight Drift & Fees**.
- **Currency Alignment**: Non-USD constituent series are converted to USD via Yahoo Finance FX pairs so international constituent returns align with USD-traded ETFs.

### General Notes
Please treat this as a fun app that is fully vibe-coded. Have fun with it, play with it but don't expect or base ANYTHING on it. It's just a demo!

