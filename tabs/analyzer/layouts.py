"""Four switchable dashboard layouts for the Demo ETF Analyzer (Polars-native).

All layouts share the exact same loaded Polars payloads and control state via
``core.session``, so switching layouts is instantaneous with zero re-downloads.
"""

from __future__ import annotations

import streamlit as st

from core import session

from . import constituents_charts


def render_layout(layout: str) -> None:
    """Dispatch to the selected layout renderer."""
    from . import view as ui

    if layout == session.LAYOUT_TOPBAR:
        _render_top_bar_tabs(ui)
    elif layout == session.LAYOUT_SPLIT:
        _render_split_screen(ui)
    elif layout == session.LAYOUT_BENTO:
        _render_bento_grid(ui)
    else:
        _render_sidebar_cockpit(ui)


# --- Layout 1: Sidebar Cockpit -----------------------------------------------


def _render_sidebar_cockpit(ui) -> None:
    """Collapsible left sidebar for all controls + tabbed main analytics workspace."""
    selected_symbol, lookback, scope, date_start, date_end = ui.render_controls_sidebar(key_prefix="sb_")

    etf_res = session.get_etf_result()
    if etf_res is None:
        ui.render_empty_etf_state(location="sidebar")
        return

    ui.render_etf_staleness_warning(selected_symbol, lookback, date_start, date_end)
    ui.render_etf_banner(etf_res)

    const_res = session.get_constituents_result()
    tab_overview, tab_contrib, tab_visuals, tab_table = st.tabs(
        [
            "📈 ETF Overview",
            "🏆 Contributors & Detractors",
            "🗺️ Treemap & Risk/Return",
            "📋 Constituents Table",
        ]
    )

    with tab_overview:
        const_count, is_approx = ui.resolve_etf_constituents_count(etf_res)
        with st.container(border=True):
            ui.render_etf_kpis(
                etf_res["etf_metrics"],
                columns=7,
                lookback=etf_res["lookback"],
                spy_metrics=etf_res.get("spy_metrics"),
                symbol=etf_res["symbol"],
                constituents_count=const_count,
                is_approx_count=is_approx,
            )
        with st.container(border=True):
            ui.render_etf_charts(etf_res, stacked=False, key_prefix="sb_")

    with tab_contrib:
        if const_res is None:
            ui.render_empty_constituents_state(location="sidebar")
        else:
            ui.render_constituents_staleness_warning(
                etf_res["symbol"],
                etf_res["lookback"],
                scope,
                etf_res.get("date_start"),
                etf_res.get("date_end"),
            )
            ui.render_constituent_source_banner(const_res)
            with st.container(border=True):
                ui.render_reconciliation_kpis(const_res["analytics"])
            with st.container(border=True):
                ui.render_contributors_panel(
                    const_res["analytics"]["metrics_df"],
                    key_prefix="sb_",
                    lookback=const_res["lookback"],
                )

    with tab_visuals:
        if const_res is None:
            ui.render_empty_constituents_state(location="sidebar")
        else:
            ui.render_constituents_staleness_warning(
                etf_res["symbol"],
                etf_res["lookback"],
                scope,
                etf_res.get("date_start"),
                etf_res.get("date_end"),
            )
            ui.render_constituent_source_banner(const_res)
            metrics_df = const_res["analytics"]["metrics_df"]
            with st.container(border=True):
                constituents_charts.render_treemap(
                    metrics_df,
                    etf_symbol=const_res["symbol"],
                    height=520,
                    key_prefix="sb_",
                    lookback=const_res["lookback"],
                )
            with st.container(border=True):
                constituents_charts.render_risk_return_scatter(
                    metrics_df,
                    etf_symbol=const_res["symbol"],
                    etf_metrics=etf_res["etf_metrics"],
                    height=460,
                    key_prefix="sb_",
                    lookback=const_res["lookback"],
                )

    with tab_table:
        if const_res is None:
            ui.render_empty_constituents_state(location="sidebar")
        else:
            ui.render_constituents_staleness_warning(
                etf_res["symbol"],
                etf_res["lookback"],
                scope,
                etf_res.get("date_start"),
                etf_res.get("date_end"),
            )
            ui.render_constituent_source_banner(const_res)
            with st.container(border=True):
                ui.render_reconciliation_kpis(const_res["analytics"])
            with st.container(border=True):
                ui.render_constituents_table(
                    const_res["analytics"]["metrics_df"],
                    key_prefix="sb_",
                    lookback=const_res["lookback"],
                )


# --- Layout 2: Top Bar + Tabs ------------------------------------------------


def _render_top_bar_tabs(ui) -> None:
    """Slim bordered top command bar (no sidebar) + focused single-screen sub-tabs."""
    selected_symbol, lookback, scope, date_start, date_end = ui.render_controls_topbar(key_prefix="tb_")

    etf_res = session.get_etf_result()
    if etf_res is None:
        ui.render_empty_etf_state(location="top")
        return

    ui.render_etf_staleness_warning(selected_symbol, lookback, date_start, date_end)
    ui.render_etf_banner(etf_res)

    const_res = session.get_constituents_result()
    tab_overview, tab_contrib, tab_visuals, tab_table = st.tabs(
        [
            "📈 ETF Overview",
            "🏆 Contributors & Detractors",
            "🗺️ Treemap & Risk/Return",
            "📋 Constituents Table",
        ]
    )

    with tab_overview:
        const_count, is_approx = ui.resolve_etf_constituents_count(etf_res)
        with st.container(border=True):
            ui.render_etf_kpis(
                etf_res["etf_metrics"],
                columns=7,
                lookback=etf_res["lookback"],
                spy_metrics=etf_res.get("spy_metrics"),
                symbol=etf_res["symbol"],
                constituents_count=const_count,
                is_approx_count=is_approx,
            )
        with st.container(border=True):
            ui.render_etf_charts(etf_res, stacked=False, key_prefix="tb_")

    with tab_contrib:
        if const_res is None:
            ui.render_empty_constituents_state(location="top")
        else:
            ui.render_constituents_staleness_warning(
                etf_res["symbol"],
                etf_res["lookback"],
                scope,
                etf_res.get("date_start"),
                etf_res.get("date_end"),
            )
            ui.render_constituent_source_banner(const_res)
            with st.container(border=True):
                ui.render_reconciliation_kpis(const_res["analytics"])
            with st.container(border=True):
                ui.render_contributors_panel(
                    const_res["analytics"]["metrics_df"],
                    key_prefix="tb_",
                    lookback=const_res["lookback"],
                )

    with tab_visuals:
        if const_res is None:
            ui.render_empty_constituents_state(location="top")
        else:
            ui.render_constituents_staleness_warning(
                etf_res["symbol"],
                etf_res["lookback"],
                scope,
                etf_res.get("date_start"),
                etf_res.get("date_end"),
            )
            ui.render_constituent_source_banner(const_res)
            metrics_df = const_res["analytics"]["metrics_df"]
            with st.container(border=True):
                constituents_charts.render_treemap(
                    metrics_df,
                    etf_symbol=const_res["symbol"],
                    height=520,
                    key_prefix="tb_",
                    lookback=const_res["lookback"],
                )
            with st.container(border=True):
                constituents_charts.render_risk_return_scatter(
                    metrics_df,
                    etf_symbol=const_res["symbol"],
                    etf_metrics=etf_res["etf_metrics"],
                    height=460,
                    key_prefix="tb_",
                    lookback=const_res["lookback"],
                )

    with tab_table:
        if const_res is None:
            ui.render_empty_constituents_state(location="top")
        else:
            ui.render_constituents_staleness_warning(
                etf_res["symbol"],
                etf_res["lookback"],
                scope,
                etf_res.get("date_start"),
                etf_res.get("date_end"),
            )
            ui.render_constituent_source_banner(const_res)
            with st.container(border=True):
                ui.render_reconciliation_kpis(const_res["analytics"])
            with st.container(border=True):
                ui.render_constituents_table(
                    const_res["analytics"]["metrics_df"],
                    key_prefix="tb_",
                    lookback=const_res["lookback"],
                )


# --- Layout 3: Wide Split-Screen Dashboard -----------------------------------


def _render_split_screen(ui) -> None:
    """Left panel shows ETF overview & charts; right panel shows constituent attribution side by side."""
    selected_symbol, lookback, scope, date_start, date_end = ui.render_controls_topbar(key_prefix="sp_")

    etf_res = session.get_etf_result()
    if etf_res is None:
        ui.render_empty_etf_state(location="top")
        return

    ui.render_etf_staleness_warning(selected_symbol, lookback, date_start, date_end)

    col_left, col_right = st.columns([1.0, 1.55], gap="medium")

    with col_left:
        with st.container(border=True):
            st.subheader(f"📈 {etf_res['symbol']} Overview")
            ui.render_etf_banner(etf_res)
            const_count, is_approx = ui.resolve_etf_constituents_count(etf_res)
            ui.render_etf_kpis(
                etf_res["etf_metrics"],
                columns=4,
                lookback=etf_res["lookback"],
                spy_metrics=etf_res.get("spy_metrics"),
                symbol=etf_res["symbol"],
                constituents_count=const_count,
                is_approx_count=is_approx,
            )
            st.divider()
            ui.render_etf_charts(etf_res, stacked=True, chart_height=300, key_prefix="sp_")

    with col_right:
        with st.container(border=True):
            st.subheader("🧩 Constituent Attribution")
            const_res = session.get_constituents_result()
            if const_res is None:
                ui.render_empty_constituents_state(location="top")
            else:
                ui.render_constituents_staleness_warning(
                    etf_res["symbol"], etf_res["lookback"], scope
                )
                ui.render_constituent_source_banner(const_res)
                ui.render_reconciliation_kpis(const_res["analytics"])

                metrics_df = const_res["analytics"]["metrics_df"]
                t_bar, t_map, t_scat, t_tbl = st.tabs(
                    ["🏆 Contributors & Detractors", "🗺️ Treemap", "⚡ Risk/Return", "📋 Table"]
                )
                with t_bar:
                    ui.render_contributors_panel(
                        metrics_df, key_prefix="sp_", lookback=const_res["lookback"]
                    )
                with t_map:
                    constituents_charts.render_treemap(
                        metrics_df,
                        etf_symbol=const_res["symbol"],
                        height=520,
                        key_prefix="sp_",
                        lookback=const_res["lookback"],
                    )
                with t_scat:
                    constituents_charts.render_risk_return_scatter(
                        metrics_df,
                        etf_symbol=const_res["symbol"],
                        etf_metrics=etf_res["etf_metrics"],
                        height=480,
                        key_prefix="sp_",
                        lookback=const_res["lookback"],
                    )
                with t_tbl:
                    ui.render_constituents_table(
                        metrics_df, key_prefix="sp_", lookback=const_res["lookback"]
                    )


# --- Layout 4: Card-Based Bento Grid -----------------------------------------


def _render_bento_grid(ui) -> None:
    """Single-page bordered Bento card grid pairing consolidated KPIs, charts, and tables."""
    selected_symbol, lookback, scope, date_start, date_end = ui.render_controls_topbar(key_prefix="bg_")

    etf_res = session.get_etf_result()
    if etf_res is None:
        ui.render_empty_etf_state(location="top")
        return

    ui.render_etf_staleness_warning(selected_symbol, lookback, date_start, date_end)
    ui.render_etf_banner(etf_res)

    const_res = session.get_constituents_result()

    # Row 1: Consolidated KPI Cards
    const_count, is_approx = ui.resolve_etf_constituents_count(etf_res)
    if const_res is not None:
        ui.render_constituents_staleness_warning(
            etf_res["symbol"],
            etf_res["lookback"],
            scope,
            etf_res.get("date_start"),
            etf_res.get("date_end"),
        )
        c_etf_kpi, c_const_kpi = st.columns([1.45, 1.0], gap="medium")
        with c_etf_kpi:
            with st.container(border=True):
                st.markdown(f"**{etf_res['symbol']} Risk & Return**")
                ui.render_etf_kpis(
                    etf_res["etf_metrics"],
                    columns=4,
                    lookback=etf_res["lookback"],
                    spy_metrics=etf_res.get("spy_metrics"),
                    symbol=etf_res["symbol"],
                    constituents_count=const_count,
                    is_approx_count=is_approx,
                )
        with c_const_kpi:
            with st.container(border=True):
                st.markdown("**Attribution Reconciliation**")
                ui.render_reconciliation_kpis(const_res["analytics"], columns=2)
    else:
        with st.container(border=True):
            ui.render_etf_kpis(
                etf_res["etf_metrics"],
                columns=7,
                lookback=etf_res["lookback"],
                spy_metrics=etf_res.get("spy_metrics"),
                symbol=etf_res["symbol"],
                constituents_count=const_count,
                is_approx_count=is_approx,
            )

    # Row 2: Two side-by-side Chart Cards
    with st.container(border=True):
        ui.render_etf_charts(etf_res, stacked=False, chart_height=350, key_prefix="bg_")

    # Row 3: Constituent Visuals + Table Cards
    if const_res is None:
        with st.container(border=True):
            ui.render_empty_constituents_state(location="top")
        return

    ui.render_constituent_source_banner(const_res)
    metrics_df = const_res["analytics"]["metrics_df"]

    with st.container(border=True):
        bento_vis = (
            st.segmented_control(
                "Constituent View",
                options=["🏆 Contributors & Detractors", "🗺️ Treemap", "⚡ Risk vs. Return"],
                default="🏆 Contributors & Detractors",
                key="bg_vis_mode",
            )
            or "🏆 Contributors & Detractors"
        )
        if bento_vis == "🏆 Contributors & Detractors":
            ui.render_contributors_panel(
                metrics_df, key_prefix="bg_", lookback=const_res["lookback"]
            )
        elif bento_vis == "🗺️ Treemap":
            constituents_charts.render_treemap(
                metrics_df,
                etf_symbol=const_res["symbol"],
                height=520,
                key_prefix="bg_",
                lookback=const_res["lookback"],
            )
        else:
            constituents_charts.render_risk_return_scatter(
                metrics_df,
                etf_symbol=const_res["symbol"],
                etf_metrics=etf_res["etf_metrics"],
                height=460,
                key_prefix="bg_",
                lookback=const_res["lookback"],
            )

    with st.container(border=True):
        ui.render_constituents_table(
            metrics_df, key_prefix="bg_", lookback=const_res["lookback"]
        )
