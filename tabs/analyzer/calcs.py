"""Pure Polars + NumPy performance, risk, and constituent attribution calculations."""

from __future__ import annotations

from datetime import date, timedelta
import math

import numpy as np
import polars as pl

LOOKBACKS: dict[str, int | None] = {
    "1M": 30,
    "3M": 91,
    "6M": 182,
    "YTD": None,
    "1Y": 365,
    "2Y": 730,
    "3Y": 1095,
}

DEFAULT_LOOKBACK: str = "YTD"

PRICING_SCOPES: dict[str, int | None] = {
    "Top 25": 25,
    "Top 50": 50,
    "Top 100": 100,
    "All": None,
}
HOLDINGS_SCOPES = PRICING_SCOPES

METRICS_SCHEMA: dict[str, pl.DataType] = {
    "ticker": pl.Utf8,
    "yf_symbol": pl.Utf8,
    "name": pl.Utf8,
    "sector": pl.Utf8,
    "weight": pl.Float64,
    "currency": pl.Utf8,
    "cumulative_return": pl.Float64,
    "annualized_return": pl.Float64,
    "volatility": pl.Float64,
    "max_drawdown": pl.Float64,
    "beta": pl.Float64,
    "return_contribution": pl.Float64,
    "status": pl.Utf8,
}


def max_lookback_bounds(today: date | None = None) -> tuple[date, date]:
    """Return the (min_date, max_date) allowed by the widest existing lookback option."""
    end = today or date.today()
    max_days = max(d for d in LOOKBACKS.values() if d is not None)
    return end - timedelta(days=max_days), end


def preset_display_range(lookback: str, today: date | None = None) -> tuple[date, date]:
    """Return the calendar display (start, end) for a preset lookback.

    For 'YTD', returns Jan 1 of the current year through today (whereas
    ``resolve_date_range`` starts in late December for prior-year close anchoring).
    """
    end = today or date.today()
    if lookback == "YTD":
        return date(end.year, 1, 1), end
    return resolve_date_range(lookback, today=end)


def resolve_date_range(lookback: str, today: date | None = None) -> tuple[date, date]:
    """Resolve a lookback label into an inclusive (start, end) calendar date window.

    For 'YTD', starts in late December of the prior year so the last trading day
    of the prior calendar year can be used as the return anchor by ``trim_ytd_window``.
    """
    if lookback not in LOOKBACKS:
        raise ValueError(f"Unsupported lookback {lookback!r}. Valid: {list(LOOKBACKS)}")

    end = today or date.today()
    days = LOOKBACKS[lookback]
    if days is None:
        start = date(end.year - 1, 12, 20)
    else:
        start = end - timedelta(days=days)
    return start, end


def trim_ytd_window(prices_df: pl.DataFrame, end: date) -> pl.DataFrame:
    """Trim a price DataFrame to anchor YTD returns at the last trading day of prior year."""
    if prices_df is None or prices_df.is_empty():
        return prices_df

    df = prices_df.filter(pl.col("date") <= end).sort("date")
    if df.is_empty():
        return df

    year_start = date(end.year, 1, 1)
    prior_rows = df.filter(pl.col("date") < year_start)
    if not prior_rows.is_empty():
        anchor_date = prior_rows["date"].max()
        return df.filter(pl.col("date") >= anchor_date).sort("date")

    return df.filter(pl.col("date") >= year_start).sort("date")


def _empty_asset_metrics() -> dict:
    return {
        "cumulative_return": float("nan"),
        "annualized_return": float("nan"),
        "volatility": float("nan"),
        "max_drawdown": float("nan"),
        "beta": float("nan"),
        "cum_series": pl.DataFrame(schema={"date": pl.Date, "cum_return": pl.Float64}),
        "drawdown_series": pl.DataFrame(schema={"date": pl.Date, "drawdown": pl.Float64}),
        "effective_start": None,
        "effective_end": None,
        "trading_days_count": 0,
    }


def _compute_beta_aligned(
    prices_df: pl.DataFrame,
    asset_col: str,
    benchmark_col: str,
) -> float:
    """Compute sample beta Cov(r_a, r_b) / Var(r_b) on overlapping valid dates."""
    if asset_col == benchmark_col:
        return 1.0
    if benchmark_col not in prices_df.columns or asset_col not in prices_df.columns:
        return float("nan")

    aligned = (
        prices_df.select(["date", asset_col, benchmark_col])
        .filter(
            pl.col(asset_col).is_not_null()
            & pl.col(asset_col).is_not_nan()
            & (pl.col(asset_col) > 0)
            & pl.col(benchmark_col).is_not_null()
            & pl.col(benchmark_col).is_not_nan()
            & (pl.col(benchmark_col) > 0)
        )
        .sort("date")
    )
    if aligned.height < 3:
        return float("nan")

    pa = aligned[asset_col].to_numpy().astype(float)
    pb = aligned[benchmark_col].to_numpy().astype(float)
    ra = pa[1:] / pa[:-1] - 1.0
    rb = pb[1:] / pb[:-1] - 1.0

    var_b = float(np.var(rb, ddof=1))
    if not math.isfinite(var_b) or var_b <= 1e-18:
        return float("nan")

    cov_ab = float(np.cov(ra, rb, ddof=1)[0, 1])
    return cov_ab / var_b if math.isfinite(cov_ab) else float("nan")


def compute_asset_metrics(
    prices_df: pl.DataFrame,
    asset_col: str,
    benchmark_col: str,
    trading_days: int = 252,
) -> dict:
    """Compute cumulative/annualized return, volatility, drawdown, and beta."""
    if prices_df is None or prices_df.is_empty() or asset_col not in prices_df.columns:
        return _empty_asset_metrics()

    asset_df = (
        prices_df.select(["date", asset_col])
        .filter(
            pl.col(asset_col).is_not_null()
            & pl.col(asset_col).is_not_nan()
            & (pl.col(asset_col) > 0)
        )
        .sort("date")
    )
    if asset_df.height < 2:
        return _empty_asset_metrics()

    dates_list = asset_df["date"].to_list()
    p = asset_df[asset_col].to_numpy().astype(float)
    daily_ret = p[1:] / p[:-1] - 1.0

    effective_start = dates_list[0]
    effective_end = dates_list[-1]
    cal_days = (effective_end - effective_start).days

    cum_return = float(p[-1] / p[0] - 1.0)

    if cal_days <= 365:
        ann_return = float("nan")
    else:
        total_growth = 1.0 + cum_return
        ann_return = (
            float(total_growth ** (365.25 / cal_days) - 1.0)
            if total_growth > 0
            else -1.0
        )

    if len(daily_ret) >= 2:
        vol = float(np.std(daily_ret, ddof=1) * math.sqrt(trading_days))
    else:
        vol = float("nan")

    wealth = p / p[0]
    cum_vals = wealth - 1.0
    running_peak = np.maximum.accumulate(wealth)
    dd_vals = wealth / running_peak - 1.0
    max_drawdown = float(np.min(dd_vals))

    cum_series = pl.DataFrame(
        {"date": dates_list, "cum_return": cum_vals.tolist()},
        schema={"date": pl.Date, "cum_return": pl.Float64},
    )
    drawdown_series = pl.DataFrame(
        {"date": dates_list, "drawdown": dd_vals.tolist()},
        schema={"date": pl.Date, "drawdown": pl.Float64},
    )

    beta = _compute_beta_aligned(prices_df, asset_col, benchmark_col)

    return {
        "cumulative_return": cum_return,
        "annualized_return": ann_return,
        "volatility": vol,
        "max_drawdown": max_drawdown,
        "beta": beta,
        "cum_series": cum_series,
        "drawdown_series": drawdown_series,
        "effective_start": effective_start,
        "effective_end": effective_end,
        "trading_days_count": int(len(daily_ret)),
    }


def _unpriced_reason(
    merged_prices: pl.DataFrame,
    yf_symbol: str,
    requested_symbols: set[str] | None,
) -> str:
    """Classify why a holding could not be priced/analyzed."""
    sym = yf_symbol.strip()
    if not sym:
        return "Not Analyzed - No symbol"
    if requested_symbols is not None and sym not in requested_symbols:
        return "Not Analyzed - Outside scope"
    if merged_prices.is_empty() or sym not in merged_prices.columns:
        return "Not Analyzed - No price data"

    valid_count = (
        merged_prices.select(pl.col(sym))
        .filter(
            pl.col(sym).is_not_null()
            & pl.col(sym).is_not_nan()
            & (pl.col(sym) > 0)
        )
        .height
    )
    if valid_count == 0:
        return "Not Analyzed - No price data"
    if valid_count < 2:
        return "Not Analyzed - Short history"
    return "Not Analyzed - Missing return"


def compute_constituent_analytics(
    holdings_df: pl.DataFrame,
    constituent_prices: pl.DataFrame,
    etf_prices: pl.DataFrame,
    etf_symbol: str,
    requested_symbols: set[str] | tuple[str, ...] | list[str] | None = None,
) -> dict:
    """Compute per-constituent performance, return contribution, and ETF reconciliation."""
    etf_metrics = compute_asset_metrics(etf_prices, etf_symbol, etf_symbol)
    etf_actual_return = etf_metrics["cumulative_return"]
    effective_start = etf_metrics["effective_start"]
    effective_end = etf_metrics["effective_end"]

    if holdings_df is None or holdings_df.is_empty():
        empty_df = pl.DataFrame(schema=METRICS_SCHEMA)
        return {
            "metrics_df": empty_df,
            "priced_count": 0,
            "total_holdings_count": 0,
            "priced_weight": 0.0,
            "unpriced_weight": 0.0,
            "unmatched_symbols": [],
            "total_priced_contribution": 0.0,
            "etf_actual_return": etf_actual_return,
            "residual_return": float("nan"),
            "contributors_count": 0,
            "detractors_count": 0,
            "effective_start": effective_start,
            "effective_end": effective_end,
        }

    # Build a combined price frame containing ETF benchmark + constituents for beta alignment
    has_const_prices = (
        constituent_prices is not None
        and not constituent_prices.is_empty()
        and "date" in constituent_prices.columns
    )
    has_etf_prices = (
        etf_prices is not None
        and not etf_prices.is_empty()
        and "date" in etf_prices.columns
        and etf_symbol in etf_prices.columns
    )

    if has_const_prices and has_etf_prices:
        etf_only = etf_prices.select(["date", etf_symbol])
        const_cols = [c for c in constituent_prices.columns if c != etf_symbol]
        merged_prices = etf_only.join(
            constituent_prices.select(const_cols),
            on="date",
            how="full",
            coalesce=True,
        ).sort("date")
    elif has_const_prices:
        merged_prices = constituent_prices.sort("date")
    elif has_etf_prices:
        merged_prices = etf_prices.select(["date", etf_symbol]).sort("date")
    else:
        merged_prices = pl.DataFrame(schema={"date": pl.Date})

    rows_out: list[dict] = []
    unmatched_symbols: list[str] = []
    priced_count = 0
    priced_weight = 0.0
    unpriced_weight = 0.0
    total_priced_contribution = 0.0
    contributors_count = 0
    detractors_count = 0

    req_set = (
        {str(s).strip() for s in requested_symbols if str(s).strip()}
        if requested_symbols is not None
        else None
    )

    for h in holdings_df.iter_rows(named=True):
        ticker = str(h.get("ticker") or "")
        yf_symbol = str(h.get("yf_symbol") or ticker)
        name = str(h.get("name") or ticker)
        sector = str(h.get("sector") or "")
        weight_raw = h.get("weight")
        weight = float(weight_raw) if weight_raw is not None and math.isfinite(float(weight_raw)) else 0.0
        currency = str(h.get("currency") or "USD")

        m = compute_asset_metrics(merged_prices, yf_symbol, etf_symbol)
        cum_ret = m["cumulative_return"]

        if math.isfinite(cum_ret):
            contrib = weight * cum_ret
            status = "Analyzed"
            priced_count += 1
            priced_weight += weight
            total_priced_contribution += contrib
            if contrib > 0:
                contributors_count += 1
            elif contrib < 0:
                detractors_count += 1
        else:
            contrib = float("nan")
            status = _unpriced_reason(merged_prices, yf_symbol, req_set)
            unpriced_weight += weight
            unmatched_symbols.append(yf_symbol)

        rows_out.append(
            {
                "ticker": ticker,
                "yf_symbol": yf_symbol,
                "name": name,
                "sector": sector,
                "weight": weight,
                "currency": currency,
                "cumulative_return": cum_ret,
                "annualized_return": m["annualized_return"],
                "volatility": m["volatility"],
                "max_drawdown": m["max_drawdown"],
                "beta": m["beta"],
                "return_contribution": contrib,
                "status": status,
            }
        )

    metrics_df = pl.DataFrame(rows_out, schema=METRICS_SCHEMA)
    # Sort descending by return_contribution, keeping unpriced (NaN/null) rows at the bottom.
    metrics_df = (
        metrics_df.with_columns(
            (
                pl.col("return_contribution").is_null()
                | pl.col("return_contribution").is_nan()
            ).alias("_is_missing_contrib")
        )
        .sort(["_is_missing_contrib", "return_contribution"], descending=[False, True])
        .drop("_is_missing_contrib")
    )

    residual_return = (
        float(etf_actual_return - total_priced_contribution)
        if math.isfinite(etf_actual_return)
        else float("nan")
    )

    return {
        "metrics_df": metrics_df,
        "priced_count": priced_count,
        "total_holdings_count": holdings_df.height,
        "priced_weight": priced_weight,
        "unpriced_weight": unpriced_weight,
        "unmatched_symbols": unmatched_symbols,
        "total_priced_contribution": total_priced_contribution,
        "etf_actual_return": etf_actual_return,
        "residual_return": residual_return,
        "contributors_count": contributors_count,
        "detractors_count": detractors_count,
        "effective_start": effective_start,
        "effective_end": effective_end,
    }
