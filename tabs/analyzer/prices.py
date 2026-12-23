"""Polars-first historical price download, batching, and FX-to-USD conversion."""

from __future__ import annotations

from datetime import date, timedelta
import math

import polars as pl
import streamlit as st
import yfinance as yf

# Direct USD quote pairs: 1 unit of CCY = rate USD -> multiply local price by rate.
_DIRECT_USD_PAIRS: dict[str, str] = {
    "EUR": "EURUSD=X",
    "GBP": "GBPUSD=X",
    "AUD": "AUDUSD=X",
    "NZD": "NZDUSD=X",
}

# Indirect USD quote pairs: 1 USD = rate CCY -> USD per 1 CCY = 1.0 / rate.
_INDIRECT_USD_PAIRS: dict[str, str] = {
    "JPY": "JPY=X",
    "CHF": "CHF=X",
    "HKD": "HKD=X",
    "TWD": "TWD=X",
    "KRW": "KRW=X",
    "CAD": "CAD=X",
    "SEK": "SEK=X",
    "DKK": "DKK=X",
    "NOK": "NOK=X",
    "SGD": "SGD=X",
    "CNY": "CNY=X",
    "CNH": "CNH=X",
    "INR": "INR=X",
    "BRL": "BRL=X",
    "MXN": "MXN=X",
    "ZAR": "ZAR=X",
    "IDR": "IDR=X",
    "MYR": "MYR=X",
    "THB": "THB=X",
    "PLN": "PLN=X",
    "TRY": "TRY=X",
    "SAR": "SAR=X",
    "AED": "AED=X",
    "ILS": "ILS=X",
    "CLP": "CLP=X",
    "PHP": "PHP=X",
}


class _EmptyDownloadError(Exception):
    """Raised when Yahoo Finance returns no usable price rows (never cached)."""


def empty_prices_df() -> pl.DataFrame:
    """Return an empty price DataFrame with the canonical date column."""
    return pl.DataFrame(schema={"date": pl.Date})


def _to_date_list(index_obj) -> list[date]:
    out: list[date] = []
    for item in index_obj:
        if hasattr(item, "date"):
            out.append(item.date())
        elif isinstance(item, date):
            out.append(item)
        else:
            out.append(date.fromisoformat(str(item)[:10]))
    return out


def _raw_close_to_polars(raw, requested_symbols: tuple[str, ...]) -> pl.DataFrame:
    """Convert yfinance download output directly into a clean Polars DataFrame."""
    if raw is None or len(raw) == 0 or "Close" not in raw:
        return empty_prices_df()

    close = raw["Close"]
    if close is None or len(close) == 0:
        return empty_prices_df()

    dates = _to_date_list(close.index)
    data: dict[str, object] = {"date": dates}
    schema: dict[str, pl.DataType] = {"date": pl.Date}
    valid_cols: list[str] = []

    if hasattr(close, "columns"):
        col_lookup = {str(c): c for c in close.columns}
        for sym in requested_symbols:
            if sym not in col_lookup:
                continue
            arr = close[col_lookup[sym]].to_numpy(dtype=float)
            # Keep only columns that contain at least one finite positive close.
            has_finite = any(math.isfinite(float(v)) and float(v) > 0 for v in arr)
            if not has_finite:
                continue
            data[sym] = arr.tolist()
            schema[sym] = pl.Float64
            valid_cols.append(sym)
    else:
        # Single-ticker Series shape
        sym = requested_symbols[0]
        arr = close.to_numpy(dtype=float)
        if any(math.isfinite(float(v)) and float(v) > 0 for v in arr):
            data[sym] = arr.tolist()
            schema[sym] = pl.Float64
            valid_cols.append(sym)

    if not valid_cols:
        return empty_prices_df()

    df = pl.DataFrame(data, schema=schema)
    df = df.with_columns([pl.col(c).fill_nan(None) for c in valid_cols])
    df = df.filter(pl.any_horizontal([pl.col(c).is_not_null() for c in valid_cols]))
    if df.is_empty():
        return empty_prices_df()

    return df.unique(subset=["date"], keep="last").sort("date")


@st.cache_data(ttl=3600, show_spinner=False, max_entries=100)
def _fetch_close_prices_cached(
    symbols: tuple[str, ...],
    start: date,
    end: date,
) -> pl.DataFrame:
    raw = yf.download(
        list(symbols),
        start=start,
        end=end + timedelta(days=1),  # yfinance end is exclusive
        auto_adjust=True,
        progress=False,
        threads=True,
        timeout=25,
    )
    df = _raw_close_to_polars(raw, symbols)
    if df.is_empty():
        raise _EmptyDownloadError()
    return df


def fetch_close_prices(
    symbols: tuple[str, ...],
    start: date,
    end: date,
) -> pl.DataFrame:
    """Fetch daily adjusted close prices as a Polars DataFrame ('date' + float64 symbol columns).

    Empty downloads are never cached.
    """
    unique_syms = tuple(dict.fromkeys(str(s).strip() for s in symbols if str(s).strip()))
    if not unique_syms:
        return empty_prices_df()
    try:
        return _fetch_close_prices_cached(unique_syms, start, end)
    except _EmptyDownloadError:
        return empty_prices_df()


def fetch_close_prices_batched(
    symbols: tuple[str, ...],
    start: date,
    end: date,
    batch_size: int = 50,
    progress_cb=None,
) -> pl.DataFrame:
    """Download close prices in batches and outer-coalesce join them in Polars on 'date'."""
    unique_syms = tuple(dict.fromkeys(str(s).strip() for s in symbols if str(s).strip()))
    if not unique_syms:
        return empty_prices_df()

    step = max(1, int(batch_size))
    batches = [
        unique_syms[i : i + step] for i in range(0, len(unique_syms), step)
    ]
    total_batches = len(batches)

    merged: pl.DataFrame | None = None
    for idx, batch in enumerate(batches, start=1):
        try:
            batch_df = fetch_close_prices(batch, start, end)
        except Exception:
            batch_df = empty_prices_df()

        if progress_cb is not None:
            progress_cb(idx, total_batches)

        if batch_df.is_empty():
            continue

        if merged is None:
            merged = batch_df
        else:
            merged = merged.join(batch_df, on="date", how="full", coalesce=True)

    if merged is None or merged.is_empty():
        return empty_prices_df()

    return merged.unique(subset=["date"], keep="last").sort("date")


def _fx_pair_for_currency(ccy: str) -> tuple[str, bool, float] | None:
    """Return (yf_fx_ticker, is_inverted, scale_factor) for converting 1 unit of ccy to USD."""
    raw = (ccy or "").strip()
    if not raw or raw.upper() == "USD":
        return None
    if raw in {"GBp", "GBX"}:
        return "GBPUSD=X", False, 0.01

    up = raw.upper()
    if up in _DIRECT_USD_PAIRS:
        return _DIRECT_USD_PAIRS[up], False, 1.0
    if up in _INDIRECT_USD_PAIRS:
        return _INDIRECT_USD_PAIRS[up], True, 1.0
    # Generic fallback for other Yahoo FX pairs (USD/CCY = CCY=X)
    if len(up) == 3 and up.isalpha():
        return f"{up}=X", True, 1.0
    return None


def fetch_fx_to_usd(
    currencies: tuple[str, ...],
    start: date,
    end: date,
) -> pl.DataFrame:
    """Fetch daily FX conversion factors (USD per 1 unit of local currency) as a Polars DataFrame."""
    req_ccys = tuple(
        dict.fromkeys(
            str(c).strip()
            for c in currencies
            if str(c).strip() and str(c).strip().upper() != "USD"
        )
    )
    if not req_ccys:
        return empty_prices_df()

    pair_map: dict[str, tuple[str, bool, float]] = {}
    yf_pairs: list[str] = []
    for ccy in req_ccys:
        spec = _fx_pair_for_currency(ccy)
        if spec is None:
            continue
        pair_map[ccy] = spec
        if spec[0] not in yf_pairs:
            yf_pairs.append(spec[0])

    if not yf_pairs:
        return empty_prices_df()

    raw_fx = fetch_close_prices(tuple(yf_pairs), start, end)
    if raw_fx.is_empty():
        return empty_prices_df()

    exprs: list[pl.Expr] = [pl.col("date")]
    out_cols: list[str] = []
    for ccy, (pair_sym, is_inverted, scale) in pair_map.items():
        if pair_sym not in raw_fx.columns:
            continue
        if is_inverted:
            expr = (
                pl.when(pl.col(pair_sym).is_not_null() & (pl.col(pair_sym) > 0))
                .then((1.0 / pl.col(pair_sym)) * scale)
                .otherwise(None)
                .cast(pl.Float64)
                .alias(ccy)
            )
        else:
            expr = (pl.col(pair_sym) * scale).cast(pl.Float64).alias(ccy)
        exprs.append(expr)
        out_cols.append(ccy)

    if not out_cols:
        return empty_prices_df()

    return raw_fx.select(exprs).sort("date")


def convert_prices_to_usd(
    prices_df: pl.DataFrame,
    symbol_currencies: dict[str, str],
    fx_df: pl.DataFrame,
) -> pl.DataFrame:
    """Convert non-USD symbol price columns to USD using aligned/filled daily FX rates.

    USD columns and symbols without a matching currency rate in ``fx_df`` are left untouched.
    """
    if prices_df is None or prices_df.is_empty():
        return prices_df
    if fx_df is None or fx_df.is_empty() or "date" not in fx_df.columns:
        return prices_df

    fx_available = {c: c for c in fx_df.columns if c != "date"}
    fx_available_upper = {c.upper(): c for c in fx_df.columns if c != "date"}
    if not fx_available:
        return prices_df

    # Determine which symbol columns need conversion and which fx column applies.
    sym_fx_specs: dict[str, tuple[str, float]] = {}
    for col in prices_df.columns:
        if col == "date":
            continue
        raw_ccy = str(symbol_currencies.get(col) or "USD").strip()
        if not raw_ccy or raw_ccy.upper() == "USD":
            continue

        if raw_ccy in fx_available:
            sym_fx_specs[col] = (fx_available[raw_ccy], 1.0)
        elif raw_ccy in {"GBp", "GBX"} and "GBP" in fx_available_upper:
            sym_fx_specs[col] = (fx_available_upper["GBP"], 0.01)
        elif raw_ccy.upper() in fx_available_upper:
            sym_fx_specs[col] = (fx_available_upper[raw_ccy.upper()], 1.0)

    if not sym_fx_specs:
        return prices_df

    used_fx_cols = sorted({fx_col for fx_col, _ in sym_fx_specs.values()})

    # Align and forward/backward-fill FX rates across the union of price and FX dates
    # so stock market holidays vs FX dates always get the nearest valid FX rate.
    fx_aligned = (
        prices_df.select(["date"])
        .join(
            fx_df.select(
                ["date", *[pl.col(c).alias(f"__fx_{c}") for c in used_fx_cols]]
            ),
            on="date",
            how="full",
            coalesce=True,
        )
        .sort("date")
        .with_columns(
            [
                pl.col(f"__fx_{c}").forward_fill().backward_fill()
                for c in used_fx_cols
            ]
        )
    )

    joined = prices_df.join(fx_aligned, on="date", how="left")

    updated_exprs: list[pl.Expr] = [pl.col("date")]
    for col in prices_df.columns:
        if col == "date":
            continue
        if col in sym_fx_specs:
            fx_col, extra_scale = sym_fx_specs[col]
            updated_exprs.append(
                (pl.col(col) * pl.col(f"__fx_{fx_col}") * extra_scale)
                .cast(pl.Float64)
                .alias(col)
            )
        else:
            updated_exprs.append(pl.col(col))

    return joined.select(updated_exprs)
