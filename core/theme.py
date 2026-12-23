"""Shared design language: colour palette and Plotly chart styling.

Every tab should take colours and chart styling from here so the app looks
consistent. The Streamlit UI colours themselves live in
``.streamlit/config.toml`` and use the same hex values.
"""

from __future__ import annotations

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

# --- Core palette (matches .streamlit/config.toml) --------------------------
ACCENT = "#42a5f5"      # primary / highlight (blue)
POSITIVE = "#26a69a"    # gains (teal-green)
NEGATIVE = "#ef5350"    # losses (red)
NEUTRAL = "#9e9e9e"     # reference lines, muted text
BACKGROUND = "#0e1117"
SURFACE = "#1a1d24"
TEXT = "#e6e6e6"
GRID = "rgba(255, 255, 255, 0.08)"

LIGHT_BACKGROUND = "#ffffff"
LIGHT_TEXT = "#1f2937"
LIGHT_GRID = "rgba(0, 0, 0, 0.08)"

PALETTES: dict[str, dict] = {
    "Classic Blue": {
        "accent": "#42a5f5",
        "positive": "#26a69a",
        "negative": "#ef5350",
        "neutral": "#9e9e9e",
        "treemap_dark": [
            [0.0, "#991b1b"],
            [0.25, "#dc2626"],
            [0.5, "#2b313c"],
            [0.75, "#16a34a"],
            [1.0, "#15803d"],
        ],
        "treemap_light": [
            [0.0, "#b91c1c"],
            [0.25, "#ef4444"],
            [0.5, "#e2e8f0"],
            [0.75, "#22c55e"],
            [1.0, "#15803d"],
        ],
    },
    "Amber Gold": {
        "accent": "#f59e0b",
        "positive": "#10b981",
        "negative": "#f43f5e",
        "neutral": "#9ca3af",
        "treemap_dark": [
            [0.0, "#9f1239"],
            [0.25, "#e11d48"],
            [0.5, "#2d2a24"],
            [0.75, "#10b981"],
            [1.0, "#047857"],
        ],
        "treemap_light": [
            [0.0, "#be123c"],
            [0.25, "#fb7185"],
            [0.5, "#f3f4f6"],
            [0.75, "#34d399"],
            [1.0, "#059669"],
        ],
    },
    "Purple Cyber": {
        "accent": "#a78bfa",
        "positive": "#2dd4bf",
        "negative": "#fb7185",
        "neutral": "#94a3b8",
        "treemap_dark": [
            [0.0, "#9f1239"],
            [0.25, "#f43f5e"],
            [0.5, "#2a2638"],
            [0.75, "#2dd4bf"],
            [1.0, "#0f766e"],
        ],
        "treemap_light": [
            [0.0, "#be123c"],
            [0.25, "#fb7185"],
            [0.5, "#ede9fe"],
            [0.75, "#2dd4bf"],
            [1.0, "#0d9488"],
        ],
    },
    "Crimson Red": {
        "accent": "#ef4444",
        "positive": "#22c55e",
        "negative": "#ef4444",
        "neutral": "#9ca3af",
        "treemap_dark": [
            [0.0, "#991b1b"],
            [0.25, "#dc2626"],
            [0.5, "#2b313c"],
            [0.75, "#16a34a"],
            [1.0, "#15803d"],
        ],
        "treemap_light": [
            [0.0, "#b91c1c"],
            [0.25, "#ef4444"],
            [0.5, "#e2e8f0"],
            [0.75, "#22c55e"],
            [1.0, "#15803d"],
        ],
    },
}
PALETTE_OPTIONS: list[str] = list(PALETTES.keys())
DEFAULT_PALETTE: str = "Amber Gold"


def _hex_to_rgba(hex_color: str, alpha: float) -> str:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgba({r}, {g}, {b}, {alpha})"


def get_palette(name: str | None = None) -> dict:
    """Return the active palette dict."""
    key = name if name in PALETTES else st.session_state.get("active_palette", DEFAULT_PALETTE)
    return PALETTES.get(key, PALETTES[DEFAULT_PALETTE])

# Distinct palette for multi-series charts. Pure red/green are left out so
# they keep meaning "loss"/"gain".
SERIES = [
    "#42a5f5", "#ffa726", "#ab47bc", "#26c6da", "#ffee58",
    "#ec407a", "#9ccc65", "#7e57c2", "#ff7043", "#8d6e63",
    "#5c6bc0", "#d4e157", "#78909c", "#f06292", "#4db6ac",
]

TEMPLATE_DARK = "demo_dark"
TEMPLATE_LIGHT = "demo_light"
TEMPLATE_NAME = TEMPLATE_DARK


def _build_template(base_name: str, text_color: str, grid_color: str) -> go.layout.Template:
    template = go.layout.Template(pio.templates[base_name])
    template.layout.update(
        paper_bgcolor="rgba(0,0,0,0)",  # blend with the Streamlit background
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=text_color, size=13),
        colorway=SERIES,
        hovermode="x unified",
        margin=dict(l=10, r=10, t=75, b=10),
        title=dict(y=0.97, yanchor="top"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, title_text=""),
        xaxis=dict(gridcolor=grid_color, zeroline=False),
        yaxis=dict(gridcolor=grid_color, zerolinecolor=NEUTRAL),
    )
    return template


def _register_templates() -> None:
    pio.templates[TEMPLATE_DARK] = _build_template("plotly_dark", TEXT, GRID)
    pio.templates[TEMPLATE_LIGHT] = _build_template("plotly_white", LIGHT_TEXT, LIGHT_GRID)


_register_templates()


def is_light_mode() -> bool:
    """Return True when the active Streamlit theme is light."""
    try:
        return st.context.theme.type == "light"
    except Exception:
        return False


def active_colors() -> dict[str, object]:
    """Return theme-aware text, background, grid, and active palette colours."""
    light = is_light_mode()
    pal = get_palette()
    return {
        "text": LIGHT_TEXT if light else TEXT,
        "background": LIGHT_BACKGROUND if light else BACKGROUND,
        "grid": LIGHT_GRID if light else GRID,
        "accent": pal["accent"],
        "positive": pal["positive"],
        "negative": pal["negative"],
        "neutral": pal["neutral"],
        "dd_fill": _hex_to_rgba(pal["negative"], 0.22),
        "treemap_scale": pal["treemap_light"] if light else pal["treemap_dark"],
    }


def ticker_colors(symbols: list[str]) -> dict[str, str]:
    """Stable symbol -> colour mapping (based on selection order)."""
    return {s: SERIES[i % len(SERIES)] for i, s in enumerate(symbols)}


def show_chart(fig: go.Figure, height: int | None = None, key: str | None = None) -> None:
    """Render a Plotly figure with the theme-matched template."""
    template_name = TEMPLATE_LIGHT if is_light_mode() else TEMPLATE_DARK
    fig.update_layout(template=template_name)
    if height:
        fig.update_layout(height=height)
    st.plotly_chart(
        fig,
        width="stretch",
        theme=None,  # keep our template instead of Streamlit's override
        config={"displaylogo": False},
        key=key,
    )


def inject_custom_css() -> None:
    """Apply theme-aware polish so navigation tabs stand out clearly."""
    light = is_light_mode()
    pal = get_palette()
    accent = pal["accent"]
    neutral = pal["neutral"]
    tab_bg = "#f3f4f6" if light else "#1a1d24"
    tab_hover = "#e5e7eb" if light else "#252a34"
    tab_border = "rgba(15, 23, 42, 0.14)" if light else "rgba(255, 255, 255, 0.12)"
    tab_text = "#374151" if light else "#d1d5db"
    active_bg = _hex_to_rgba(accent, 0.14 if light else 0.20)
    active_shadow = _hex_to_rgba(accent, 0.35)
    active_text = "#0f172a" if light else "#ffffff"
    btn_hover_bg = _hex_to_rgba(accent, 0.85)
    seg_active_bg = _hex_to_rgba(accent, 0.12 if light else 0.20)
    seg_hover_bg = _hex_to_rgba(accent, 0.06 if light else 0.10)

    st.markdown(
        f"""
        <style>
        /* Override Streamlit's primary CSS variable where supported */
        :root {{
            --primary-color: {accent};
        }}
        /* Keep content cleanly below Streamlit's top header bar (stHeader) */
        .block-container {{
            padding-top: 4.25rem;
            padding-bottom: 2rem;
        }}
        .app-header-title {{
            font-size: 1.55rem;
            font-weight: 700;
            line-height: 1.15;
            margin: 0;
            padding: 0;
            white-space: nowrap;
        }}
        .app-header-label {{
            font-size: 0.78rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.06em;
            color: {neutral};
            margin-right: 0.25rem;
            white-space: nowrap;
        }}
        /* Primary buttons (Analyze ETF, Load Constituents) */
        button[data-testid="stBaseButton-primary"],
        button[kind="primary"] {{
            background-color: {accent} !important;
            border-color: {accent} !important;
            color: #ffffff !important;
        }}
        button[data-testid="stBaseButton-primary"]:hover,
        button[kind="primary"]:hover {{
            background-color: {btn_hover_bg} !important;
            border-color: {accent} !important;
        }}
        button[data-testid="stBaseButton-primary"]:disabled,
        button[kind="primary"]:disabled {{
            opacity: 0.45 !important;
        }}
        /* Secondary buttons hover/focus */
        button[data-testid="stBaseButton-secondary"]:hover,
        button[kind="secondary"]:hover {{
            border-color: {accent} !important;
            color: {accent} !important;
        }}
        /* Segmented controls (Layout, Lookback Horizon, Holdings Scope, Chart series, Filters) */
        button[data-testid="stBaseButton-segmented_controlActive"],
        button[kind="segmented_controlActive"] {{
            background-color: {seg_active_bg} !important;
            border-color: {accent} !important;
            color: {accent} !important;
        }}
        button[data-testid="stBaseButton-segmented_controlActive"]:hover,
        button[kind="segmented_controlActive"]:hover {{
            background-color: {active_bg} !important;
            border-color: {accent} !important;
            color: {accent} !important;
        }}
        button[data-testid="stBaseButton-segmented_control"]:hover,
        button[kind="segmented_control"]:hover {{
            border-color: {accent} !important;
            background-color: {seg_hover_bg} !important;
            color: {accent} !important;
        }}
        /* Toggle switches */
        div[data-testid="stToggle"] label[data-baseweb="checkbox"] input:checked + div,
        div[data-baseweb="checkbox"] input:checked + div {{
            background-color: {accent} !important;
            border-color: {accent} !important;
        }}
        /* Selectbox & date input focus rings */
        div[data-baseweb="select"] > div:focus-within,
        div[data-baseweb="input"]:focus-within,
        div[data-baseweb="base-input"]:focus-within {{
            border-color: {accent} !important;
            box-shadow: 0 0 0 1px {active_shadow} !important;
        }}
        /* Progress bar */
        div[data-testid="stProgress"] div[role="progressbar"] > div > div {{
            background-color: {accent} !important;
        }}
        /* Calendar selected date highlight */
        div[data-baseweb="calendar"] [aria-selected="true"]::after {{
            background-color: {accent} !important;
        }}
        /* Elevated pill styling for st.tabs */
        div[data-testid="stTabs"] button[role="tab"] {{
            background-color: {tab_bg};
            border: 1px solid {tab_border};
            border-radius: 8px;
            padding: 0.48rem 1.05rem;
            margin-right: 0.45rem;
            margin-bottom: 0.35rem;
            color: {tab_text};
            transition: background-color 0.15s ease, border-color 0.15s ease, color 0.15s ease;
        }}
        div[data-testid="stTabs"] button[role="tab"] p {{
            font-size: 0.96rem;
            font-weight: 600;
            letter-spacing: 0.01em;
        }}
        div[data-testid="stTabs"] button[role="tab"]:hover {{
            background-color: {tab_hover};
            border-color: {accent};
            color: {active_text};
        }}
        div[data-testid="stTabs"] button[role="tab"][aria-selected="true"] {{
            background-color: {active_bg};
            border-color: {accent};
            color: {active_text};
            box-shadow: 0 0 0 1px {active_shadow};
        }}
        div[data-testid="stTabs"] div[data-baseweb="tab-highlight"] {{
            background-color: {accent};
            height: 3px;
            border-radius: 2px;
        }}
        div[data-testid="stTabs"] div[data-baseweb="tab-list"] {{
            gap: 0.2rem;
            border-bottom: 1px solid {tab_border};
            padding-bottom: 0.2rem;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )
