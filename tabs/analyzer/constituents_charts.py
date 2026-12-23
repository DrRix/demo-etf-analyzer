"""Constituent attribution and risk/return visualizations (Polars-native)."""

from __future__ import annotations

import math

import numpy as np
import plotly.graph_objects as go
import polars as pl
import streamlit as st

from core import theme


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


_MISSING_SECTORS = frozenset(
    {"", "-", "--", "n/a", "na", "unclassified", "unknown", "unassigned", "other"}
)


def _unique_bar_labels(rows: list[dict]) -> list[str]:
    """Create unique y-axis labels so duplicate display tickers never collide."""
    counts: dict[str, int] = {}
    for r in rows:
        t = str(r.get("ticker") or r.get("yf_symbol") or "")
        counts[t] = counts.get(t, 0) + 1

    labels: list[str] = []
    for r in rows:
        t = str(r.get("ticker") or r.get("yf_symbol") or "")
        yf_sym = str(r.get("yf_symbol") or t)
        if counts.get(t, 0) > 1 and yf_sym != t:
            labels.append(f"{t} ({yf_sym})")
        else:
            labels.append(t)
    return labels


def render_contributors_vs_detractors(
    metrics_df: pl.DataFrame,
    top_k: int = 10,
    key_prefix: str = "",
    lookback: str = "YTD",
) -> None:
    """Render summary metric pills and a diverging horizontal bar chart of top contributors vs. detractors."""
    ret_label = f"{lookback} Return"
    if metrics_df is None or metrics_df.is_empty():
        st.info("No constituent metrics available.")
        return

    valid_df = metrics_df.filter(
        pl.col("return_contribution").is_not_null()
        & pl.col("return_contribution").is_not_nan()
    )
    if valid_df.is_empty():
        st.info("No analyzed constituent return contributions available for this selection.")
        return

    contributors_df = valid_df.filter(pl.col("return_contribution") > 0).sort(
        "return_contribution", descending=True
    )
    detractors_df = valid_df.filter(pl.col("return_contribution") < 0).sort(
        "return_contribution", descending=False
    )

    contrib_count = contributors_df.height
    detract_count = detractors_df.height

    top_k_df = contributors_df.head(top_k)
    bot_k_df = detractors_df.head(top_k)

    top_k_sum = float(top_k_df["return_contribution"].sum() or 0.0)
    bot_k_sum = float(bot_k_df["return_contribution"].sum() or 0.0)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric(
        "Contributors",
        f"{contrib_count}",
        help="Analyzed holdings with positive return contribution (> 0%).",
    )
    c2.metric(
        "Detractors",
        f"{detract_count}",
        help="Analyzed holdings with negative return contribution (< 0%).",
    )
    c3.metric(
        f"Top {top_k} Contributors",
        f"{top_k_sum:+.2%}",
        help=f"Sum of return contributions across the top {top_k} positive contributors.",
    )
    c4.metric(
        f"Bottom {top_k} Detractors",
        f"{bot_k_sum:+.2%}",
        help=f"Sum of return contributions across the bottom {top_k} negative detractors.",
    )

    chart_df = pl.concat([bot_k_df, top_k_df]).sort("return_contribution", descending=False)
    if chart_df.is_empty():
        st.info("All analyzed holdings had exactly 0.00% return contribution.")
        return

    rows = chart_df.to_dicts()
    y_labels = _unique_bar_labels(rows)
    x_vals = [float(r["return_contribution"]) for r in rows]
    active = theme.active_colors()
    bar_colors = [active["positive"] if v >= 0 else active["negative"] for v in x_vals]

    bar_texts: list[str] = []
    customdata: list[list[str]] = []
    for r in rows:
        contrib = float(r["return_contribution"])
        text_label = f"{contrib:+.2%}"
        bar_texts.append(f" {text_label}" if contrib >= 0 else f"{text_label} ")
        customdata.append(
            [
                str(r.get("name") or r.get("ticker") or ""),
                str(r.get("ticker") or ""),
                _fmt_pct(r.get("weight")),
                _fmt_pct(r.get("cumulative_return"), signed=True),
                _fmt_pct(contrib, signed=True),
                _fmt_pct(r.get("volatility")),
                _fmt_num(r.get("beta")),
            ]
        )

    min_x = min(0.0, min(x_vals))
    max_x = max(0.0, max(x_vals))
    span = max(max_x - min_x, 1e-4)
    pad_left = span * 0.20 if min_x < 0 else span * 0.05
    pad_right = span * 0.20 if max_x > 0 else span * 0.05

    fig = go.Figure(
        go.Bar(
            x=x_vals,
            y=y_labels,
            orientation="h",
            marker=dict(color=bar_colors),
            text=bar_texts,
            textposition="outside",
            cliponaxis=False,
            customdata=customdata,
            hovertemplate=(
                "<b>%{customdata[0]}</b> (%{customdata[1]})<br>"
                "Weight: %{customdata[2]}<br>"
                f"{ret_label}: %{{customdata[3]}}<br>"
                "Return Contribution: %{customdata[4]}<br>"
                "Annualized Volatility: %{customdata[5]}<br>"
                "Beta vs. ETF: %{customdata[6]}<extra></extra>"
            ),
        )
    )
    fig.add_vline(x=0, line_dash="dash", line_color=active["neutral"], line_width=1)
    fig.update_layout(
        title=f"Top {top_k} Contributors vs. Bottom {top_k} Detractors",
        xaxis=dict(
            title=f"Return Contribution (Weight × {ret_label})",
            tickformat=".2%",
            range=[min_x - pad_left, max_x + pad_right],
        ),
        yaxis=dict(title="", automargin=True),
        showlegend=False,
        hovermode="y",
        margin=dict(l=10, r=30, t=70, b=20),
    )
    chart_height = max(400, 28 * len(rows) + 120)
    theme.show_chart(fig, height=chart_height, key=f"{key_prefix}etf_contrib_detract_bar")


def _filter_visual_metrics(metrics_df: pl.DataFrame | None) -> pl.DataFrame | None:
    if metrics_df is None or metrics_df.is_empty():
        st.info("No constituent metrics available.")
        return None

    valid_df = metrics_df.filter(
        pl.col("weight").is_not_null()
        & (pl.col("weight") > 0)
        & pl.col("return_contribution").is_not_null()
        & pl.col("return_contribution").is_not_nan()
        & pl.col("cumulative_return").is_not_null()
        & pl.col("cumulative_return").is_not_nan()
    )
    if valid_df.is_empty():
        st.info("No analyzed holdings with positive weights are available to visualize.")
        return None
    return valid_df


def render_treemap(
    metrics_df: pl.DataFrame,
    etf_symbol: str,
    height: int = 540,
    key_prefix: str = "",
    lookback: str = "YTD",
) -> None:
    """Render an interactive weight/contribution Holdings Treemap."""
    valid_df = _filter_visual_metrics(metrics_df)
    if valid_df is None:
        return
    _render_treemap(valid_df, etf_symbol, height=height, key_prefix=key_prefix, lookback=lookback)


def render_risk_return_scatter(
    metrics_df: pl.DataFrame,
    etf_symbol: str,
    etf_metrics: dict,
    height: int = 480,
    key_prefix: str = "",
    lookback: str = "YTD",
) -> None:
    """Render a constituent Risk vs. Return Scatter plot with ETF overlay."""
    valid_df = _filter_visual_metrics(metrics_df)
    if valid_df is None:
        return
    _render_risk_return_scatter(
        valid_df, etf_symbol, etf_metrics, height=height, key_prefix=key_prefix, lookback=lookback
    )


def render_treemap_and_scatter(
    metrics_df: pl.DataFrame,
    etf_symbol: str,
    etf_metrics: dict,
    key_prefix: str = "",
    lookback: str = "YTD",
) -> None:
    """Render an interactive weight/contribution Treemap and a Risk vs. Return Scatter plot."""
    valid_df = _filter_visual_metrics(metrics_df)
    if valid_df is None:
        return

    _render_treemap(valid_df, etf_symbol, key_prefix=key_prefix, lookback=lookback)
    st.divider()
    _render_risk_return_scatter(
        valid_df, etf_symbol, etf_metrics, key_prefix=key_prefix, lookback=lookback
    )


def _render_treemap(
    valid_df: pl.DataFrame,
    etf_symbol: str,
    height: int = 540,
    key_prefix: str = "",
    lookback: str = "YTD",
) -> None:
    ret_label = f"{lookback} Return"
    color_mode = (
        st.segmented_control(
            "Treemap color metric",
            options=["contrib", "return"],
            format_func=lambda m: "Return Contribution" if m == "contrib" else ret_label,
            default="contrib",
            key=f"{key_prefix}treemap_color_mode",
        )
        or "contrib"
    )
    use_contrib = color_mode == "contrib"
    color_mode_label = "Return Contribution" if use_contrib else ret_label

    rows = valid_df.to_dicts()
    cleaned_sectors: list[str] = []
    for r in rows:
        raw_sec = str(r.get("sector") or "").strip()
        if raw_sec.lower() in _MISSING_SECTORS:
            cleaned_sectors.append("Other")
        else:
            cleaned_sectors.append(raw_sec)
    real_sectors = {s for s in cleaned_sectors if s != "Other"}
    group_by_sector = len(real_sectors) >= 1

    root_id = f"root:{etf_symbol}"
    ids: list[str] = [root_id]
    labels: list[str] = [etf_symbol]
    parents: list[str] = [""]
    values: list[float] = [0.0]
    colors: list[float] = [0.0]
    node_texts: list[str] = [""]
    customdata: list[list[str]] = [["", "", "", "", "", ""]]

    total_weight = sum(float(r["weight"]) for r in rows)
    total_contrib = sum(float(r["return_contribution"]) for r in rows)
    weighted_ret = (
        sum(float(r["weight"]) * float(r["cumulative_return"]) for r in rows) / total_weight
        if total_weight > 0
        else 0.0
    )
    values[0] = total_weight
    colors[0] = 0.0
    customdata[0] = [
        f"{etf_symbol} Analyzed Holdings",
        etf_symbol,
        "All Sectors",
        _fmt_pct(total_weight),
        _fmt_pct(weighted_ret, signed=True),
        _fmt_pct(total_contrib, signed=True),
    ]

    if group_by_sector:
        sector_buckets: dict[str, list[dict]] = {}
        for r, sec in zip(rows, cleaned_sectors):
            sector_buckets.setdefault(sec, []).append(r)

        for sec, sec_rows in sector_buckets.items():
            sec_id = f"sec:{sec}"
            sec_weight = sum(float(r["weight"]) for r in sec_rows)
            sec_contrib = sum(float(r["return_contribution"]) for r in sec_rows)
            sec_ret = (
                sum(float(r["weight"]) * float(r["cumulative_return"]) for r in sec_rows)
                / sec_weight
                if sec_weight > 0
                else 0.0
            )
            sec_metric = sec_contrib if use_contrib else sec_ret
            ids.append(sec_id)
            labels.append(sec)
            parents.append(root_id)
            values.append(sec_weight)
            # Keep sector headers neutral slate (cmid=0.0) so leaf tiles pop cleanly
            colors.append(0.0)
            node_texts.append(f"<b>{sec}</b>  {sec_weight:.1%} ({sec_metric:+.2%})")
            customdata.append(
                [
                    sec,
                    "—",
                    sec,
                    _fmt_pct(sec_weight),
                    _fmt_pct(sec_ret, signed=True),
                    _fmt_pct(sec_contrib, signed=True),
                ]
            )

            for idx, r in enumerate(sec_rows):
                _append_leaf_node(
                    r=r,
                    sec=sec,
                    parent_id=sec_id,
                    idx=idx,
                    use_contrib=use_contrib,
                    ids=ids,
                    labels=labels,
                    parents=parents,
                    values=values,
                    colors=colors,
                    node_texts=node_texts,
                    customdata=customdata,
                )
    else:
        for idx, r in enumerate(rows):
            _append_leaf_node(
                r=r,
                sec="",
                parent_id=root_id,
                idx=idx,
                use_contrib=use_contrib,
                ids=ids,
                labels=labels,
                parents=parents,
                values=values,
                colors=colors,
                node_texts=node_texts,
                customdata=customdata,
            )

    leaf_colors = [
        float(r["return_contribution"]) if use_contrib else float(r["cumulative_return"])
        for r in rows
    ]
    abs_leaf = [abs(v) for v in leaf_colors if math.isfinite(v)]
    if len(abs_leaf) >= 10:
        raw_bound = float(np.percentile(abs_leaf, 95))
        if raw_bound <= 1e-6:
            raw_bound = max(abs_leaf, default=0.0)
    else:
        raw_bound = max(abs_leaf, default=0.0)
    bound = raw_bound if raw_bound > 1e-6 else 0.01

    active = theme.active_colors()
    if theme.is_light_mode():
        colorscale = [
            [0.0, "#b91c1c"],
            [0.25, "#ef4444"],
            [0.5, "#e2e8f0"],
            [0.75, "#22c55e"],
            [1.0, "#15803d"],
        ]
    else:
        colorscale = [
            [0.0, "#991b1b"],
            [0.25, "#dc2626"],
            [0.5, "#2b313c"],
            [0.75, "#16a34a"],
            [1.0, "#15803d"],
        ]

    if group_by_sector:
        hovertemplate = (
            "<b>%{customdata[0]}</b> (%{customdata[1]})<br>"
            "Sector: %{customdata[2]}<br>"
            "Weight: %{customdata[3]}<br>"
            f"{ret_label}: %{{customdata[4]}}<br>"
            "Return Contribution: %{customdata[5]}<extra></extra>"
        )
    else:
        hovertemplate = (
            "<b>%{customdata[0]}</b> (%{customdata[1]})<br>"
            "Weight: %{customdata[3]}<br>"
            f"{ret_label}: %{{customdata[4]}}<br>"
            "Return Contribution: %{customdata[5]}<extra></extra>"
        )

    fig = go.Figure(
        go.Treemap(
            ids=ids,
            labels=labels,
            parents=parents,
            values=values,
            text=node_texts,
            texttemplate="%{text}",
            textposition="middle center",
            branchvalues="total",
            root_color="rgba(0,0,0,0)",
            tiling=dict(pad=2),
            marker=dict(
                colors=colors,
                coloraxis="coloraxis",
                line=dict(width=1, color=active["background"]),
            ),
            customdata=customdata,
            hovertemplate=hovertemplate,
        )
    )
    fig.update_layout(
        title=(
            f"{etf_symbol} Holdings Treemap · {len(rows)} Analyzed "
            f"({total_weight:.1%} of ETF) · Color = {color_mode_label}"
        ),
        uniformtext=dict(minsize=10, mode="hide"),
        coloraxis=dict(
            colorscale=colorscale,
            autocolorscale=False,
            cmid=0.0,
            cmin=-bound,
            cmax=bound,
            colorbar=dict(title=color_mode_label, tickformat=".2%"),
        ),
        margin=dict(l=10, r=10, t=65, b=10),
    )
    theme.show_chart(fig, height=height, key=f"{key_prefix}etf_constituents_treemap")


def _append_leaf_node(
    *,
    r: dict,
    sec: str,
    parent_id: str,
    idx: int,
    use_contrib: bool,
    ids: list[str],
    labels: list[str],
    parents: list[str],
    values: list[float],
    colors: list[float],
    node_texts: list[str],
    customdata: list[list[str]],
) -> None:
    ticker = str(r.get("ticker") or r.get("yf_symbol") or f"H{idx}")
    yf_sym = str(r.get("yf_symbol") or ticker)
    name = str(r.get("name") or ticker)
    weight = float(r["weight"])
    ret = float(r["cumulative_return"])
    contrib = float(r["return_contribution"])
    metric_val = contrib if use_contrib else ret
    metric_label = "Contribution" if use_contrib else "Return"

    ids.append(f"leaf:{yf_sym}:{idx}")
    labels.append(ticker)
    parents.append(parent_id)
    values.append(weight)
    colors.append(metric_val)
    node_texts.append(
        f"<b>{ticker}</b><br>Weight: {weight:.1%}<br>{metric_label}: {metric_val:+.2%}"
    )
    customdata.append(
        [
            name,
            ticker,
            sec,
            _fmt_pct(weight),
            _fmt_pct(ret, signed=True),
            _fmt_pct(contrib, signed=True),
        ]
    )


def _render_risk_return_scatter(
    valid_df: pl.DataFrame,
    etf_symbol: str,
    etf_metrics: dict,
    height: int = 480,
    key_prefix: str = "",
    lookback: str = "YTD",
) -> None:
    ret_label = f"{lookback} Return"
    scatter_df = valid_df.filter(
        pl.col("volatility").is_not_null() & pl.col("volatility").is_not_nan()
    )
    if scatter_df.is_empty():
        st.info("Not enough daily observations to plot constituent Risk vs. Return.")
        return

    rows = scatter_df.to_dicts()
    max_w = max((float(r["weight"]) for r in rows), default=0.0) or 1.0

    pos_rows = [r for r in rows if float(r["return_contribution"]) >= 0]
    neg_rows = [r for r in rows if float(r["return_contribution"]) < 0]

    fig = go.Figure()
    active = theme.active_colors()

    for label, group_rows, color in [
        ("Contributors (+)", pos_rows, active["positive"]),
        ("Detractors (-)", neg_rows, active["negative"]),
    ]:
        if not group_rows:
            continue
        x_vals = [float(r["volatility"]) for r in group_rows]
        y_vals = [float(r["cumulative_return"]) for r in group_rows]
        sizes = [
            9.0 + 33.0 * math.sqrt(max(float(r["weight"]), 0.0) / max_w)
            for r in group_rows
        ]
        customdata = [
            [
                str(r.get("name") or r.get("ticker") or ""),
                str(r.get("ticker") or ""),
                _fmt_pct(r.get("weight")),
                _fmt_pct(r.get("cumulative_return"), signed=True),
                _fmt_pct(r.get("volatility")),
                _fmt_pct(r.get("return_contribution"), signed=True),
                _fmt_num(r.get("beta")),
            ]
            for r in group_rows
        ]
        fig.add_trace(
            go.Scatter(
                x=x_vals,
                y=y_vals,
                name=label,
                mode="markers",
                marker=dict(
                    size=sizes,
                    color=color,
                    opacity=0.82,
                    line=dict(width=1, color=active["background"]),
                ),
                customdata=customdata,
                hovertemplate=(
                    "<b>%{customdata[0]}</b> (%{customdata[1]})<br>"
                    "Weight: %{customdata[2]}<br>"
                    f"{ret_label}: %{{customdata[3]}}<br>"
                    "Annualized Volatility: %{customdata[4]}<br>"
                    "Return Contribution: %{customdata[5]}<br>"
                    "Beta vs. ETF: %{customdata[6]}<extra></extra>"
                ),
            )
        )

    # On-chart ticker labels for top 8 holdings by weight
    top_labeled = sorted(rows, key=lambda r: float(r["weight"]), reverse=True)[:8]
    if top_labeled:
        fig.add_trace(
            go.Scatter(
                x=[float(r["volatility"]) for r in top_labeled],
                y=[float(r["cumulative_return"]) for r in top_labeled],
                mode="text",
                text=[str(r.get("ticker") or r.get("yf_symbol") or "") for r in top_labeled],
                textposition="top center",
                textfont=dict(size=10, color=active["text"]),
                showlegend=False,
                hoverinfo="skip",
            )
        )

    etf_vol = etf_metrics.get("volatility") if etf_metrics else None
    etf_ret = etf_metrics.get("cumulative_return") if etf_metrics else None
    has_etf_point = _is_finite(etf_vol) and _is_finite(etf_ret)
    if has_etf_point:
        etf_vol_f = float(etf_vol)
        etf_ret_f = float(etf_ret)
        fig.add_vline(
            x=etf_vol_f,
            line_dash="dash",
            line_color=active["accent"],
            line_width=1,
            opacity=0.65,
        )
        fig.add_hline(
            y=etf_ret_f,
            line_dash="dash",
            line_color=active["accent"],
            line_width=1,
            opacity=0.65,
        )
        fig.add_trace(
            go.Scatter(
                x=[etf_vol_f],
                y=[etf_ret_f],
                name=f"{etf_symbol} (ETF)",
                mode="markers+text",
                text=[etf_symbol],
                textposition="top center",
                marker=dict(
                    symbol="diamond",
                    size=16,
                    color=active["accent"],
                    line=dict(width=2, color=active["text"]),
                ),
                hovertemplate=(
                    f"<b>{etf_symbol} (Selected ETF)</b><br>"
                    f"{ret_label}: %{{y:+.2%}}<br>"
                    "Annualized Volatility: %{x:.2%}<extra></extra>"
                ),
            )
        )

        quadrant_font = dict(size=11, color=active["neutral"])
        for qx, qy, xanchor, yanchor, qtext in [
            (0.01, 0.99, "left", "top", "Outperformed · Lower Risk"),
            (0.99, 0.99, "right", "top", "Outperformed · Higher Risk"),
            (0.01, 0.01, "left", "bottom", "Underperformed · Lower Risk"),
            (0.99, 0.01, "right", "bottom", "Underperformed · Higher Risk"),
        ]:
            fig.add_annotation(
                x=qx,
                y=qy,
                xref="paper",
                yref="paper",
                xanchor=xanchor,
                yanchor=yanchor,
                text=qtext,
                showarrow=False,
                font=quadrant_font,
            )

    fig.add_hline(y=0, line_dash="dot", line_color=active["neutral"], line_width=1)
    fig.update_layout(
        title=f"Constituent Risk vs. Return ({etf_symbol} Overlaid, Bubble Size = Weight)",
        xaxis=dict(title="Annualized Volatility", tickformat=".1%"),
        yaxis=dict(title=ret_label, tickformat=".1%"),
        hovermode="closest",
    )
    theme.show_chart(fig, height=height, key=f"{key_prefix}etf_risk_return_scatter")
    st.caption(
        f"**How to read this chart:** Each bubble is an analyzed holding — "
        f"**X-axis** = Annualized Volatility (risk), **Y-axis** = {ret_label}, "
        f"**bubble size** = ETF Weight, **color** = Green (Contributor) / Red (Detractor). "
        f"The **blue diamond** marks **{etf_symbol}**; dashed crosshairs split holdings that "
        f"outperformed or underperformed the ETF at lower or higher risk."
    )
