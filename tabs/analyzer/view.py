"""Main ETF Analyzer view: shared controls, data loaders, reusable UI blocks, and layout dispatch."""

from __future__ import annotations

from datetime import date
import math

import plotly.graph_objects as go
import polars as pl
import streamlit as st

from core import session, theme

from . import calcs, catalog, constituents_charts, holdings, layouts, prices


def _is_finite(val: object) -> bool:
    if val is None:
        return False
    try:
        return math.isfinite(float(val))
    except (TypeError, ValueError):
        return False


def _fmt_pct(val: object, signed: bool = False) -> str:
    if not _is_finite(val):
        return "—"
    return f"{float(val):+.2%}" if signed else f"{float(val):.2%}"


def _fmt_num(val: object, decimals: int = 2) -> str:
    if not _is_finite(val):
        return "—"
    return f"{float(val):.{decimals}f}"


def render(layout: str | None = None) -> None:
    """Render the Equity Index ETF Analyzer using the selected layout."""
    active_layout = layout or session.get_active_layout()
    layouts.render_layout(active_layout)


# --- Shared Control Helpers --------------------------------------------------


def _resolve_filtered_etfs(category: str) -> list[catalog.EtfInfo]:
    filtered = catalog.ETF_CATALOG if category == "All" else catalog.filter_catalog(category)
    return filtered or catalog.ETF_CATALOG


def _sync_scope_for_symbol(symbol: str, prev_symbol: str | None) -> None:
    if prev_symbol != symbol:
        etf_info = catalog.get_etf(symbol)
        session.set_control(session.CTRL_SCOPE, catalog.default_pricing_scope(etf_info))
        session.clear_constituents_result()


def _clamp_date_range(
    start: date, end: date, min_date: date, max_date: date
) -> tuple[date, date]:
    s = min(max(start, min_date), max_date)
    e = min(max(end, min_date), max_date)
    if s > e:
        s, e = e, s
    return s, e


def _init_lookback_state() -> tuple[str, date, date, bool]:
    min_date, max_date = calcs.max_lookback_bounds()
    lookback_opts = list(calcs.LOOKBACKS)
    saved_lb = str(session.get_control(session.CTRL_LOOKBACK, calcs.DEFAULT_LOOKBACK))
    if saved_lb not in lookback_opts:
        saved_lb = calcs.DEFAULT_LOOKBACK

    is_custom = bool(session.get_control(session.CTRL_DATE_CUSTOM, False))
    saved_start = session.get_control(session.CTRL_DATE_START)
    saved_end = session.get_control(session.CTRL_DATE_END)

    if isinstance(saved_start, date) and isinstance(saved_end, date):
        d_start, d_end = _clamp_date_range(saved_start, saved_end, min_date, max_date)
    else:
        d_start, d_end = calcs.preset_display_range(saved_lb, today=max_date)
        d_start, d_end = _clamp_date_range(d_start, d_end, min_date, max_date)
        is_custom = False

    session.set_control(session.CTRL_LOOKBACK, saved_lb)
    session.set_control(session.CTRL_DATE_START, d_start)
    session.set_control(session.CTRL_DATE_END, d_end)
    session.set_control(session.CTRL_DATE_CUSTOM, is_custom)
    return saved_lb, d_start, d_end, is_custom


def _on_lookback_preset_change(key_prefix: str) -> None:
    lb = st.session_state.get(f"{key_prefix}lookback")
    if lb in calcs.LOOKBACKS:
        min_date, max_date = calcs.max_lookback_bounds()
        start, end = calcs.preset_display_range(lb, today=max_date)
        start, end = _clamp_date_range(start, end, min_date, max_date)
        session.set_control(session.CTRL_LOOKBACK, lb)
        session.set_control(session.CTRL_DATE_START, start)
        session.set_control(session.CTRL_DATE_END, end)
        session.set_control(session.CTRL_DATE_CUSTOM, False)
        st.session_state[f"{key_prefix}date_range"] = (start, end)


def _on_date_range_change(key_prefix: str) -> None:
    picked = st.session_state.get(f"{key_prefix}date_range")
    if not isinstance(picked, (tuple, list)) or len(picked) != 2:
        return
    d0, d1 = picked
    if not (isinstance(d0, date) and isinstance(d1, date)):
        return
    min_date, max_date = calcs.max_lookback_bounds()
    start, end = _clamp_date_range(d0, d1, min_date, max_date)
    saved_lb = str(session.get_control(session.CTRL_LOOKBACK, calcs.DEFAULT_LOOKBACK))
    preset_start, preset_end = calcs.preset_display_range(saved_lb, today=max_date)
    is_custom = (start, end) != _clamp_date_range(
        preset_start, preset_end, min_date, max_date
    )
    session.set_control(session.CTRL_DATE_START, start)
    session.set_control(session.CTRL_DATE_END, end)
    session.set_control(session.CTRL_DATE_CUSTOM, is_custom)
    if is_custom:
        st.session_state[f"{key_prefix}lookback"] = None


def _render_lookback_controls(
    lb_container,
    date_container,
    key_prefix: str,
) -> tuple[str, date, date]:
    """Render synced Lookback Horizon segmented control and bounded Date Range calendar."""
    min_date, max_date = calcs.max_lookback_bounds()
    lookback_opts = list(calcs.LOOKBACKS)
    saved_lb, d_start, d_end, is_custom = _init_lookback_state()

    lb_key = f"{key_prefix}lookback"
    date_key = f"{key_prefix}date_range"

    desired_lb = None if is_custom else saved_lb
    if lb_key not in st.session_state:
        st.session_state[lb_key] = desired_lb
    elif not is_custom and st.session_state[lb_key] != desired_lb:
        st.session_state[lb_key] = desired_lb
    elif is_custom and st.session_state[lb_key] is not None:
        st.session_state[lb_key] = None

    current_widget_dates = st.session_state.get(date_key)
    is_mid_selection = (
        isinstance(current_widget_dates, (tuple, list)) and len(current_widget_dates) == 1
    )
    if not is_mid_selection and current_widget_dates != (d_start, d_end):
        st.session_state[date_key] = (d_start, d_end)

    lb_container.segmented_control(
        "Lookback Horizon",
        options=lookback_opts,
        key=lb_key,
        on_change=_on_lookback_preset_change,
        args=(key_prefix,),
    )

    date_container.date_input(
        "Date Range",
        min_value=min_date,
        max_value=max_date,
        format="YYYY-MM-DD",
        key=date_key,
        on_change=_on_date_range_change,
        args=(key_prefix,),
        help=(
            f"Pick custom start and end dates between {min_date:%d %b %Y} "
            f"and {max_date:%d %b %Y} (max 3Y lookback)."
        ),
    )

    _, final_start, final_end, final_custom = _init_lookback_state()
    effective_lookback = "Custom" if final_custom else str(
        session.get_control(session.CTRL_LOOKBACK, calcs.DEFAULT_LOOKBACK)
    )
    return effective_lookback, final_start, final_end


def render_controls_sidebar(key_prefix: str = "sb_") -> tuple[str, str, str, date, date]:
    """Render all ETF & Constituent controls inside the collapsible left sidebar."""
    cat_options = ["All", *catalog.CATEGORIES]
    saved_cat = str(session.get_control(session.CTRL_CATEGORY, "All"))
    cat_idx = cat_options.index(saved_cat) if saved_cat in cat_options else 0

    with st.sidebar:
        st.subheader("1. Equity Index ETF")
        category = st.selectbox(
            "Category",
            options=cat_options,
            index=cat_idx,
            key=f"{key_prefix}category",
        )
        session.set_control(session.CTRL_CATEGORY, category)

        filtered_etfs = _resolve_filtered_etfs(category)
        symbols = [e.symbol for e in filtered_etfs]
        etf_by_symbol = {e.symbol: e for e in filtered_etfs}
        saved_sym = str(session.get_control(session.CTRL_SYMBOL, symbols[0]))
        sym_idx = symbols.index(saved_sym) if saved_sym in symbols else 0

        selected_symbol = st.selectbox(
            "Equity Index ETF",
            options=symbols,
            index=sym_idx,
            format_func=lambda s: f"{etf_by_symbol[s].symbol} — {etf_by_symbol[s].index_tracked}",
            key=f"{key_prefix}symbol",
        )
        session.set_control(session.CTRL_SYMBOL, selected_symbol)

        lookback, date_start, date_end = _render_lookback_controls(
            st, st, key_prefix=key_prefix
        )

        analyze_clicked = st.button(
            "Analyze ETF",
            type="primary",
            icon=":material/query_stats:",
            width="stretch",
            key=f"{key_prefix}analyze_btn",
        )

        st.divider()
        st.subheader("2. Constituents")

        scope_opts = list(calcs.HOLDINGS_SCOPES)
        etf_info = catalog.get_etf(selected_symbol)
        saved_scope = str(
            session.get_control(session.CTRL_SCOPE, catalog.default_pricing_scope(etf_info))
        )
        if saved_scope not in scope_opts:
            saved_scope = catalog.default_pricing_scope(etf_info)

        scope = (
            st.segmented_control(
                "Holdings Scope",
                options=scope_opts,
                default=saved_scope,
                key=f"{key_prefix}scope",
                help="Number of top holdings (by weight) to analyze for attribution.",
            )
            or saved_scope
        )
        session.set_control(session.CTRL_SCOPE, scope)

        etf_res = session.get_etf_result()
        load_const_clicked = st.button(
            "Load Constituents",
            type="primary",
            icon=":material/pie_chart:",
            width="stretch",
            disabled=etf_res is None,
            key=f"{key_prefix}load_const_btn",
            help="Run Analyze ETF first, then load constituent attribution."
            if etf_res is None
            else "Fetch holdings and compute constituent return contribution.",
        )

    if analyze_clicked:
        run_etf_analysis(selected_symbol, lookback, date_start, date_end)

    if load_const_clicked:
        latest_etf = session.get_etf_result()
        if latest_etf is not None:
            run_constituent_attribution(latest_etf, scope)

    return selected_symbol, lookback, scope, date_start, date_end


def render_controls_topbar(key_prefix: str = "tb_") -> tuple[str, str, str, date, date]:
    """Render a compact bordered top command bar (used by Top Bar, Split-Screen, and Bento)."""
    cat_options = ["All", *catalog.CATEGORIES]
    saved_cat = str(session.get_control(session.CTRL_CATEGORY, "All"))
    cat_idx = cat_options.index(saved_cat) if saved_cat in cat_options else 0

    with st.container(border=True):
        r1_cat, r1_etf, r1_lb, r1_btn = st.columns([1.0, 2.1, 2.2, 1.0], vertical_alignment="bottom")

        category = r1_cat.selectbox(
            "Category",
            options=cat_options,
            index=cat_idx,
            key=f"{key_prefix}category",
        )
        session.set_control(session.CTRL_CATEGORY, category)

        filtered_etfs = _resolve_filtered_etfs(category)
        symbols = [e.symbol for e in filtered_etfs]
        etf_by_symbol = {e.symbol: e for e in filtered_etfs}
        saved_sym = str(session.get_control(session.CTRL_SYMBOL, symbols[0]))
        sym_idx = symbols.index(saved_sym) if saved_sym in symbols else 0

        selected_symbol = r1_etf.selectbox(
            "Equity Index ETF",
            options=symbols,
            index=sym_idx,
            format_func=lambda s: (
                f"{etf_by_symbol[s].symbol} — {etf_by_symbol[s].name} "
                f"({etf_by_symbol[s].index_tracked})"
            ),
            key=f"{key_prefix}symbol",
        )
        session.set_control(session.CTRL_SYMBOL, selected_symbol)

        r2_date, r2_scope, r2_btn = st.columns([1.45, 1.85, 1.1], vertical_alignment="bottom")

        lookback, date_start, date_end = _render_lookback_controls(
            r1_lb, r2_date, key_prefix=key_prefix
        )

        analyze_clicked = r1_btn.button(
            "Analyze ETF",
            type="primary",
            icon=":material/query_stats:",
            width="stretch",
            key=f"{key_prefix}analyze_btn",
        )

        scope_opts = list(calcs.HOLDINGS_SCOPES)
        etf_info = catalog.get_etf(selected_symbol)
        saved_scope = str(
            session.get_control(session.CTRL_SCOPE, catalog.default_pricing_scope(etf_info))
        )
        if saved_scope not in scope_opts:
            saved_scope = catalog.default_pricing_scope(etf_info)

        scope = (
            r2_scope.segmented_control(
                "Holdings Scope",
                options=scope_opts,
                default=saved_scope,
                key=f"{key_prefix}scope",
                help="Number of top holdings (by weight) to analyze for attribution.",
            )
            or saved_scope
        )
        session.set_control(session.CTRL_SCOPE, scope)

        etf_res = session.get_etf_result()
        load_const_clicked = r2_btn.button(
            "Load Constituents",
            type="primary",
            icon=":material/pie_chart:",
            width="stretch",
            disabled=etf_res is None,
            key=f"{key_prefix}load_const_btn",
            help="Run Analyze ETF first, then load constituent attribution."
            if etf_res is None
            else "Fetch holdings and compute constituent return contribution.",
        )

    if analyze_clicked:
        run_etf_analysis(selected_symbol, lookback, date_start, date_end)

    if load_const_clicked:
        latest_etf = session.get_etf_result()
        if latest_etf is not None:
            run_constituent_attribution(latest_etf, scope)

    return selected_symbol, lookback, scope, date_start, date_end


# --- Data Loading Actions ----------------------------------------------------


def run_etf_analysis(
    symbol: str,
    lookback: str,
    date_start: date | None = None,
    date_end: date | None = None,
) -> None:
    if lookback == "Custom" and date_start is not None and date_end is not None:
        start, end = date_start, date_end
    else:
        start, end = calcs.resolve_date_range(lookback)
    fetch_symbols = (symbol,) if symbol == "SPY" else (symbol, "SPY")

    try:
        with st.spinner(f"Loading {symbol} price history..."):
            raw_prices = prices.fetch_close_prices(fetch_symbols, start, end)
    except Exception as exc:
        st.error(f"Failed to download ETF prices for {symbol}: {exc}")
        return

    if raw_prices is None or raw_prices.is_empty() or symbol not in raw_prices.columns:
        st.error(f"No historical price data available for {symbol} over this lookback horizon.")
        return

    etf_prices = calcs.trim_ytd_window(raw_prices, end) if lookback == "YTD" else raw_prices
    if etf_prices.get_column(symbol).drop_nulls().len() < 2:
        st.error(f"Not enough trading days for {symbol} in the selected lookback horizon.")
        return

    bench_col = "SPY" if "SPY" in etf_prices.columns else symbol
    etf_metrics = calcs.compute_asset_metrics(etf_prices, symbol, bench_col)
    spy_metrics = (
        calcs.compute_asset_metrics(etf_prices, "SPY", "SPY")
        if symbol != "SPY" and "SPY" in etf_prices.columns
        else None
    )

    etf_info = catalog.get_etf(symbol)
    prev_res = session.get_etf_result()
    prev_symbol = prev_res.get("symbol") if prev_res else None

    session.set_etf_result(
        {
            "symbol": symbol,
            "lookback": lookback,
            "start": start,
            "end": end,
            "date_start": date_start if date_start is not None else start,
            "date_end": date_end if date_end is not None else end,
            "etf_info": etf_info,
            "etf_prices": etf_prices,
            "etf_metrics": etf_metrics,
            "spy_metrics": spy_metrics,
        }
    )

    _sync_scope_for_symbol(symbol, prev_symbol)


def run_constituent_attribution(etf_res: dict, scope: str) -> None:
    symbol: str = etf_res["symbol"]
    lookback: str = etf_res["lookback"]
    start = etf_res["start"]
    end = etf_res["end"]
    etf_prices: pl.DataFrame = etf_res["etf_prices"]

    try:
        with st.spinner(f"Fetching {symbol} constituent holdings..."):
            holdings_payload = holdings.fetch_etf_holdings(symbol)
    except Exception as exc:
        st.error(f"Failed to fetch holdings for {symbol}: {exc}")
        return

    session.set_holdings_data(holdings_payload)
    holdings_df: pl.DataFrame = holdings_payload.get("holdings_df", pl.DataFrame())
    if holdings_df is None or holdings_df.is_empty():
        st.error(
            holdings_payload.get("error_note")
            or f"No constituent equity holdings available for {symbol}."
        )
        return

    limit = calcs.HOLDINGS_SCOPES.get(scope)
    scoped_df = holdings_df.head(limit) if limit is not None else holdings_df

    yf_symbols = tuple(
        dict.fromkeys(
            s.strip()
            for s in scoped_df["yf_symbol"].to_list()
            if isinstance(s, str) and s.strip()
        )
    )
    if not yf_symbols:
        st.error(f"No valid Yahoo Finance symbols mapped for {symbol} holdings.")
        return

    progress_bar = st.progress(
        0.0, text=f"Downloading constituent prices (0/{len(yf_symbols)} symbols)..."
    )

    def _progress_cb(completed: int, total: int, *_: object) -> None:
        ratio = min(max(float(completed) / max(float(total), 1.0), 0.0), 1.0)
        progress_bar.progress(
            ratio,
            text=f"Downloading constituent prices (batch {completed}/{total})...",
        )

    try:
        constituent_prices = prices.fetch_close_prices_batched(
            yf_symbols, start, end, progress_cb=_progress_cb
        )

        if (
            constituent_prices is not None
            and not constituent_prices.is_empty()
            and "currency" in scoped_df.columns
        ):
            priced_cols = set(constituent_prices.columns) - {"date"}
            non_usd_df = scoped_df.filter(
                pl.col("yf_symbol").is_in(list(priced_cols))
                & pl.col("currency").is_not_null()
                & (pl.col("currency").str.strip_chars() != "")
                & (pl.col("currency").str.to_uppercase() != "USD")
            )
            if not non_usd_df.is_empty():
                symbol_currencies = {
                    str(r["yf_symbol"]): str(r["currency"]).strip()
                    for r in non_usd_df.select(["yf_symbol", "currency"]).to_dicts()
                }
                unique_ccys = tuple(sorted(set(symbol_currencies.values())))
                progress_bar.progress(
                    0.95,
                    text=f"Fetching FX rates ({', '.join(unique_ccys)} → USD)...",
                )
                fx_df = prices.fetch_fx_to_usd(unique_ccys, start, end)
                if fx_df is not None and not fx_df.is_empty():
                    constituent_prices = prices.convert_prices_to_usd(
                        constituent_prices, symbol_currencies, fx_df
                    )

        needs_sectors = (
            "sector" not in scoped_df.columns
            or scoped_df.filter(
                pl.col("sector").is_null()
                | pl.col("sector")
                .cast(pl.Utf8)
                .str.strip_chars()
                .is_in(["", "-", "—", "N/A", "Unknown"])
            ).height
            > 0
        )
        if needs_sectors:
            progress_bar.progress(
                0.98,
                text="Fetching GICS sectors for analyzed holdings...",
            )
            try:
                holdings_df = holdings.enrich_missing_sectors(holdings_df, yf_symbols)
            except Exception:
                pass
    except Exception as exc:
        st.error(f"Failed to download constituent prices for {symbol}: {exc}")
        return
    finally:
        progress_bar.empty()

    if (
        lookback == "YTD"
        and constituent_prices is not None
        and not constituent_prices.is_empty()
    ):
        constituent_prices = calcs.trim_ytd_window(constituent_prices, end)

    analytics = calcs.compute_constituent_analytics(
        holdings_df=holdings_df,
        constituent_prices=constituent_prices,
        etf_prices=etf_prices,
        etf_symbol=symbol,
        requested_symbols=yf_symbols,
    )

    session.set_constituents_result(
        {
            "symbol": symbol,
            "lookback": lookback,
            "date_start": etf_res.get("date_start", start),
            "date_end": etf_res.get("date_end", end),
            "scope": scope,
            "source_name": holdings_payload.get("source_name"),
            "source_tier": holdings_payload.get(
                "source_tier",
                "yfinance_fallback" if holdings_payload.get("is_fallback") else "official",
            ),
            "as_of_date": holdings_payload.get("as_of_date"),
            "is_fallback": bool(holdings_payload.get("is_fallback", False)),
            "error_note": holdings_payload.get("error_note"),
            "analytics": analytics,
        }
    )


# --- Reusable UI Building Blocks ---------------------------------------------


def render_empty_etf_state(location: str = "sidebar") -> None:
    where = "in the left sidebar" if location == "sidebar" else "above"
    st.info(
        f"Select an Equity Index ETF and Lookback Horizon {where}, then press **Analyze ETF**.",
        icon=":material/query_stats:",
    )


def render_empty_constituents_state(location: str = "sidebar") -> None:
    where = "in the left sidebar" if location == "sidebar" else "in the top bar"
    st.info(
        f"Choose a Holdings Scope {where} and press **Load Constituents** "
        "to see which holdings added to and subtracted from ETF value.",
        icon=":material/pie_chart:",
    )


def render_etf_staleness_warning(
    symbol: str,
    lookback: str,
    start: date | None = None,
    end: date | None = None,
) -> None:
    if session.etf_data_is_stale(symbol, lookback, start=start, end=end):
        st.warning(
            "Selected ETF, Lookback Horizon, or Date Range changed since the last run. "
            "Press **Analyze ETF** to refresh.",
            icon=":material/refresh:",
        )


def render_constituents_staleness_warning(
    symbol: str,
    lookback: str,
    scope: str,
    start: date | None = None,
    end: date | None = None,
) -> None:
    if session.constituents_data_is_stale(
        symbol, lookback, scope, start=start, end=end
    ):
        st.warning(
            "ETF, Lookback Horizon, Date Range, or Holdings Scope changed since constituents "
            "were last loaded. Press **Load Constituents** to refresh.",
            icon=":material/refresh:",
        )


def render_etf_banner(etf_res: dict) -> None:
    etf_info: catalog.EtfInfo = etf_res["etf_info"]
    lookback: str = etf_res["lookback"]
    etf_metrics: dict = etf_res["etf_metrics"]
    eff_start = etf_metrics["effective_start"]
    eff_end = etf_metrics["effective_end"]
    trading_days = etf_metrics["trading_days_count"]

    st.caption(
        f"**{etf_info.symbol}** ({etf_info.name}) · Tracks **{etf_info.index_tracked}** · "
        f"Issuer: **{etf_info.issuer}** · "
        f"Lookback Horizon: **{eff_start:%d %b %Y} → {eff_end:%d %b %Y}** "
        f"({trading_days} trading days, {lookback})"
    )


def render_etf_kpis(
    etf_metrics: dict,
    columns: int = 7,
    lookback: str = "YTD",
    *,
    spy_metrics: dict | None = None,
    symbol: str | None = None,
    constituents_count: int | None = None,
    is_approx_count: bool = False,
) -> None:
    ann_ret = etf_metrics.get("annualized_return")
    cagr_display = _fmt_pct(ann_ret, signed=True) if _is_finite(ann_ret) else "—"
    cagr_help = (
        "Compound annual growth rate over the >1Y lookback horizon."
        if _is_finite(ann_ret)
        else "Annualized Return (CAGR) is only displayed for lookback horizons longer than 1 year (> 365 calendar days)."
    )

    if constituents_count is not None:
        const_display = f"~{constituents_count:,}" if is_approx_count else f"{constituents_count:,}"
        const_help = (
            "Approximate constituent count from catalog. Press Load Constituents for the exact count."
            if is_approx_count
            else "Total number of equity holdings loaded for this ETF."
        )
    else:
        const_display = "—"
        const_help = "Press Load Constituents to see the exact number of holdings."

    spy_ret_val = (
        spy_metrics.get("cumulative_return")
        if spy_metrics is not None
        else (etf_metrics.get("cumulative_return") if symbol == "SPY" else None)
    )
    spy_ret_help = (
        "Selected ETF is SPY — matches total return over the same period."
        if symbol == "SPY" and spy_metrics is None
        else f"SPY total return over the exact same {lookback} period."
    )

    items = [
        (
            f"{lookback} Return",
            _fmt_pct(etf_metrics.get("cumulative_return"), signed=True),
            f"Total {lookback} return (dividend- and split-adjusted close) over the lookback horizon.",
        ),
        ("Annualized Return (CAGR)", cagr_display, cagr_help),
        (
            "Annualized Volatility",
            _fmt_pct(etf_metrics.get("volatility")),
            "Annualized standard deviation of daily returns (√252).",
        ),
        (
            "Max Drawdown",
            _fmt_pct(etf_metrics.get("max_drawdown")),
            "Largest peak-to-trough decline during the lookback horizon.",
        ),
        (
            "Beta vs. SPY",
            _fmt_num(etf_metrics.get("beta")),
            "Daily return sensitivity vs. SPY (covariance / variance).",
        ),
        ("Constituents", const_display, const_help),
        (
            f"SPY {lookback} Return",
            _fmt_pct(spy_ret_val, signed=True),
            spy_ret_help,
        ),
    ]

    for row_start in range(0, len(items), columns):
        chunk = items[row_start : row_start + columns]
        cols = st.columns(len(chunk))
        for col, (label, val, help_txt) in zip(cols, chunk):
            col.metric(label, val, help=help_txt)


def resolve_etf_constituents_count(etf_res: dict) -> tuple[int | None, bool]:
    """Return (count, is_approx) using loaded constituents if available, else catalog estimate."""
    symbol = str(etf_res.get("symbol") or "").upper()
    const_res = session.get_constituents_result()
    if const_res and str(const_res.get("symbol") or "").upper() == symbol:
        total = const_res.get("analytics", {}).get("total_holdings_count")
        if total is not None:
            return int(total), False

    holdings_data = session.get_holdings_data()
    if holdings_data and str(holdings_data.get("symbol") or "").upper() == symbol:
        hdf = holdings_data.get("holdings_df")
        if hdf is not None and not hdf.is_empty():
            return int(hdf.height), False

    etf_info = etf_res.get("etf_info")
    if etf_info is not None and getattr(etf_info, "approx_holdings", None):
        return int(etf_info.approx_holdings), True

    return None, False


def render_etf_charts(
    etf_res: dict,
    *,
    stacked: bool = False,
    chart_height: int = 370,
    key_prefix: str = "",
) -> None:
    symbol: str = etf_res["symbol"]
    lookback = str(etf_res.get("lookback") or "YTD")
    ret_label = f"{lookback} Return"
    etf_metrics: dict = etf_res["etf_metrics"]
    spy_metrics: dict | None = etf_res.get("spy_metrics")
    etf_prices: pl.DataFrame = etf_res["etf_prices"]

    col_mode, col_spy = st.columns([2, 1.4], vertical_alignment="bottom")
    chart_mode = (
        col_mode.segmented_control(
            "Chart series",
            options=["return", "price"],
            format_func=lambda m: ret_label if m == "return" else "Price",
            default="return",
            key=f"{key_prefix}perf_chart_mode",
        )
        or "return"
    )
    compare_spy = False
    if symbol != "SPY" and spy_metrics is not None and "SPY" in etf_prices.columns:
        compare_spy = col_spy.toggle(
            "Compare vs. SPY",
            value=False,
            key=f"{key_prefix}compare_spy",
        )

    if stacked:
        _render_etf_performance_chart(
            symbol=symbol,
            etf_prices=etf_prices,
            etf_metrics=etf_metrics,
            spy_metrics=spy_metrics,
            chart_mode=chart_mode,
            compare_spy=compare_spy,
            lookback=lookback,
            height=chart_height,
            key=f"{key_prefix}etf_overview_perf_chart",
        )
        _render_etf_drawdown_chart(
            symbol=symbol,
            etf_metrics=etf_metrics,
            height=max(240, chart_height - 50),
            key=f"{key_prefix}etf_overview_dd_chart",
        )
    else:
        col_perf, col_dd = st.columns([1.35, 1], gap="medium")
        with col_perf:
            _render_etf_performance_chart(
                symbol=symbol,
                etf_prices=etf_prices,
                etf_metrics=etf_metrics,
                spy_metrics=spy_metrics,
                chart_mode=chart_mode,
                compare_spy=compare_spy,
                lookback=lookback,
                height=chart_height,
                key=f"{key_prefix}etf_overview_perf_chart",
            )
        with col_dd:
            _render_etf_drawdown_chart(
                symbol=symbol,
                etf_metrics=etf_metrics,
                height=chart_height,
                key=f"{key_prefix}etf_overview_dd_chart",
            )


def _render_etf_performance_chart(
    *,
    symbol: str,
    etf_prices: pl.DataFrame,
    etf_metrics: dict,
    spy_metrics: dict | None,
    chart_mode: str,
    compare_spy: bool,
    lookback: str = "YTD",
    height: int = 370,
    key: str = "etf_overview_perf_chart",
) -> None:
    fig = go.Figure()
    active = theme.active_colors()
    ret_label = f"{lookback} Return"

    if chart_mode == "return":
        cum_df: pl.DataFrame = etf_metrics["cum_series"]
        fig.add_trace(
            go.Scatter(
                x=cum_df["date"].to_list(),
                y=cum_df["cum_return"].to_list(),
                name=symbol,
                mode="lines",
                line=dict(color=active["accent"], width=2.5),
                hovertemplate=f"{symbol}: %{{y:+.2%}}<extra></extra>",
            )
        )
        if compare_spy and spy_metrics is not None:
            spy_cum: pl.DataFrame = spy_metrics["cum_series"]
            fig.add_trace(
                go.Scatter(
                    x=spy_cum["date"].to_list(),
                    y=spy_cum["cum_return"].to_list(),
                    name="SPY",
                    mode="lines",
                    line=dict(color=active["neutral"], width=2, dash="dash"),
                    hovertemplate="SPY: %{y:+.2%}<extra></extra>",
                )
            )
        fig.add_hline(y=0, line_dash="dot", line_color=active["neutral"], line_width=1)
        fig.update_layout(
            title=f"{symbol} {ret_label}" + (" vs. SPY" if compare_spy else ""),
            yaxis=dict(title=ret_label, tickformat=".1%"),
        )
    else:
        etf_series = etf_prices.select(["date", symbol]).drop_nulls()
        fig.add_trace(
            go.Scatter(
                x=etf_series["date"].to_list(),
                y=etf_series[symbol].to_list(),
                name=symbol,
                mode="lines",
                line=dict(color=active["accent"], width=2.5),
                hovertemplate=f"{symbol}: $%{{y:,.2f}}<extra></extra>",
            )
        )
        if compare_spy and "SPY" in etf_prices.columns:
            spy_series = etf_prices.select(["date", "SPY"]).drop_nulls()
            fig.add_trace(
                go.Scatter(
                    x=spy_series["date"].to_list(),
                    y=spy_series["SPY"].to_list(),
                    name="SPY (Right Axis)",
                    yaxis="y2",
                    mode="lines",
                    line=dict(color=active["neutral"], width=2, dash="dash"),
                    hovertemplate="SPY: $%{y:,.2f}<extra></extra>",
                )
            )
            fig.update_layout(
                yaxis2=dict(
                    title="SPY Price ($)",
                    overlaying="y",
                    side="right",
                    tickformat="$,.2f",
                    showgrid=False,
                )
            )
        fig.update_layout(
            title=f"{symbol} Adjusted Close (Dividend- & Split-Adjusted)"
            + (" vs. SPY" if compare_spy else ""),
            yaxis=dict(title=f"{symbol} Adjusted Close ($)", tickformat="$,.2f"),
        )

    theme.show_chart(fig, height=height, key=key)


def _render_etf_drawdown_chart(
    *,
    symbol: str,
    etf_metrics: dict,
    height: int = 370,
    key: str = "etf_overview_dd_chart",
) -> None:
    dd_df: pl.DataFrame = etf_metrics["drawdown_series"]
    active = theme.active_colors()
    fig = go.Figure(
        go.Scatter(
            x=dd_df["date"].to_list(),
            y=dd_df["drawdown"].to_list(),
            name=f"{symbol} Drawdown",
            mode="lines",
            fill="tozeroy",
            line=dict(color=active["negative"], width=1.8),
            fillcolor=active["dd_fill"],
            hovertemplate="%{x|%d %b %Y}<br>Drawdown: %{y:.2%}<extra></extra>",
        )
    )
    fig.add_hline(y=0, line_dash="dot", line_color=active["neutral"], line_width=1)
    fig.update_layout(
        title=f"{symbol} Drawdown",
        yaxis=dict(title="Drawdown", tickformat=".1%"),
        showlegend=False,
    )
    theme.show_chart(fig, height=height, key=key)


def render_constituent_source_banner(const_res: dict) -> None:
    source_name = const_res.get("source_name") or "Official Issuer Feed"
    as_of_date = const_res.get("as_of_date") or "Latest available"
    source_tier = const_res.get("source_tier") or (
        "yfinance_fallback" if const_res.get("is_fallback") else "official"
    )
    error_note = const_res.get("error_note")

    if source_tier == "official":
        st.caption(
            f"Holdings Source: **{source_name}** · As-of Date: **{as_of_date}** · "
            f"Holdings Scope: **{const_res.get('scope')}**"
        )
    elif source_tier == "sec_nport":
        st.info(
            f"Holdings Source: **{source_name}** · As-of Date: **{as_of_date}** · "
            f"Holdings Scope: **{const_res.get('scope')}** — Official quarterly SEC filing "
            "(daily issuer feed unavailable).",
            icon=":material/info:",
        )
    else:
        note_suffix = f" ({error_note})" if error_note else ""
        st.warning(
            f"Daily issuer feed and SEC filing were unavailable — displaying **{source_name}** "
            f"Top 10 fallback holdings{note_suffix}.",
            icon=":material/warning:",
        )


def render_reconciliation_kpis(analytics: dict, columns: int = 4) -> None:
    priced_count = int(analytics.get("priced_count", 0))
    total_count = int(analytics.get("total_holdings_count", 0))
    priced_weight = float(analytics.get("priced_weight", 0.0))
    total_contrib = float(analytics.get("total_priced_contribution", 0.0))
    etf_actual = float(analytics.get("etf_actual_return", 0.0))
    residual = float(analytics.get("residual_return", 0.0))

    items = [
        (
            "Analyzed Holdings",
            f"{priced_count} / {total_count}",
            f"{priced_weight:.1%} weight covered",
            "off",
            "Number of ETF equity holdings with valid price series over this lookback horizon.",
        ),
        (
            "Analyzed Contribution",
            _fmt_pct(total_contrib, signed=True),
            None,
            "off",
            "Sum of current holding weight × constituent total return over the lookback horizon "
            "(dividend- and split-adjusted close) across all analyzed holdings.",
        ),
        (
            "Actual ETF Return",
            _fmt_pct(etf_actual, signed=True),
            None,
            "off",
            "Actual ETF total return over the lookback horizon "
            "(dividend- and split-adjusted close).",
        ),
        (
            "Residual",
            _fmt_pct(residual, signed=True),
            "Remaining / Drift & Fees",
            "off",
            "Actual ETF Return minus Analyzed Contribution. Captures holdings not analyzed "
            "outside the scope, weight drift over time, cash drag, and fund expenses.",
        ),
    ]

    for row_start in range(0, len(items), columns):
        chunk = items[row_start : row_start + columns]
        cols = st.columns(len(chunk))
        for col, (label, val, delta, delta_color, help_txt) in zip(cols, chunk):
            col.metric(label, val, delta=delta, delta_color=delta_color, help=help_txt)


def render_contributors_panel(
    metrics_df: pl.DataFrame, key_prefix: str = "", lookback: str = "YTD"
) -> None:
    top_k = (
        st.segmented_control(
            "Top / Bottom K",
            options=[5, 10, 15, 20],
            default=10,
            key=f"{key_prefix}const_top_k",
        )
        or 10
    )
    constituents_charts.render_contributors_vs_detractors(
        metrics_df, top_k=int(top_k), key_prefix=key_prefix, lookback=lookback
    )


def render_constituents_table(
    metrics_df: pl.DataFrame, key_prefix: str = "", lookback: str = "YTD"
) -> None:
    st.subheader("Constituent Metrics Breakdown")
    if metrics_df is None or metrics_df.is_empty():
        st.info("No constituent rows to display.")
        return

    col_search, col_filter = st.columns([2, 1.5], vertical_alignment="bottom")
    query = (
        col_search.text_input(
            "Search ticker or company name",
            placeholder="e.g. NVDA, Microsoft, ASML...",
            key=f"{key_prefix}const_table_search",
        )
        .strip()
        .lower()
    )
    sign_filter = (
        col_filter.segmented_control(
            "Filter",
            options=["All", "Contributors (+)", "Detractors (-)"],
            default="All",
            key=f"{key_prefix}const_table_filter",
        )
        or "All"
    )

    filtered = metrics_df
    if query:
        filtered = filtered.filter(
            pl.col("ticker").cast(pl.Utf8).str.to_lowercase().str.contains(query, literal=True)
            | pl.col("name").cast(pl.Utf8).str.to_lowercase().str.contains(query, literal=True)
        )

    if sign_filter == "Contributors (+)":
        filtered = filtered.filter(
            pl.col("return_contribution").is_not_null()
            & (pl.col("return_contribution") > 0)
        )
    elif sign_filter == "Detractors (-)":
        filtered = filtered.filter(
            pl.col("return_contribution").is_not_null()
            & (pl.col("return_contribution") < 0)
        )

    if filtered.is_empty():
        st.info("No constituents match the active search or filter.")
        return

    pct_cols = [
        "weight",
        "cumulative_return",
        "annualized_return",
        "volatility",
        "max_drawdown",
        "return_contribution",
    ]
    num_cols = ["beta"]

    clean_exprs: list[pl.Expr] = [
        pl.col("ticker"),
        pl.col("name"),
        pl.col("sector"),
        pl.col("currency"),
        pl.col("status"),
    ]
    for c in pct_cols:
        clean_exprs.append(
            pl.when(pl.col(c).is_not_null() & pl.col(c).is_not_nan())
            .then(pl.col(c) * 100.0)
            .otherwise(None)
            .alias(c)
        )
    for c in num_cols:
        clean_exprs.append(
            pl.when(pl.col(c).is_not_null() & pl.col(c).is_not_nan())
            .then(pl.col(c))
            .otherwise(None)
            .alias(c)
        )

    display_df = filtered.select(clean_exprs).select(
        [
            "ticker",
            "name",
            "sector",
            "currency",
            "weight",
            "cumulative_return",
            "return_contribution",
            "annualized_return",
            "volatility",
            "max_drawdown",
            "beta",
            "status",
        ]
    )

    st.dataframe(
        display_df,
        width="stretch",
        hide_index=True,
        column_config={
            "ticker": st.column_config.TextColumn("Ticker", pinned=True),
            "name": st.column_config.TextColumn("Name", width="medium"),
            "sector": st.column_config.TextColumn("Sector"),
            "currency": st.column_config.TextColumn("CCY", width="small"),
            "weight": st.column_config.NumberColumn("Weight", format="%.2f%%"),
            "cumulative_return": st.column_config.NumberColumn(
                f"{lookback} Return", format="%+.2f%%"
            ),
            "return_contribution": st.column_config.NumberColumn(
                "Return Contribution", format="%+.2f%%"
            ),
            "annualized_return": st.column_config.NumberColumn(
                "CAGR", format="%+.2f%%"
            ),
            "volatility": st.column_config.NumberColumn(
                "Volatility", format="%.2f%%"
            ),
            "max_drawdown": st.column_config.NumberColumn(
                "Max Drawdown", format="%.2f%%"
            ),
            "beta": st.column_config.NumberColumn("Beta vs. ETF", format="%.2f"),
            "status": st.column_config.TextColumn("Status", width="medium"),
        },
    )

    st.caption(
        "Methodology: Return contribution uses current ETF constituent weights multiplied by "
        "each stock's USD-converted total return over the lookback horizon "
        "(dividend- and split-adjusted close). Residuals reflect holdings not analyzed outside "
        "the selected holdings scope, weight drift over time, cash drag, and ETF expenses."
    )
