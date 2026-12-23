"""Central place for everything stored in ``st.session_state``.

Tabs should use these helpers instead of touching session_state keys directly,
so the shape of the shared state is defined in one place.
"""

from __future__ import annotations

from datetime import date

import streamlit as st

ETF_RESULT = "etf_result"
HOLDINGS_DATA = "holdings_data"
CONSTITUENTS_RESULT = "constituents_result"
ACTIVE_LAYOUT = "active_layout"
ACTIVE_PALETTE = "active_palette"

# Canonical shared control values (preserved when switching layouts)
CTRL_CATEGORY = "ctrl_etf_category"
CTRL_SYMBOL = "ctrl_etf_symbol"
CTRL_LOOKBACK = "ctrl_etf_lookback"
CTRL_DATE_START = "ctrl_etf_date_start"
CTRL_DATE_END = "ctrl_etf_date_end"
CTRL_DATE_CUSTOM = "ctrl_etf_date_custom"
CTRL_SCOPE = "ctrl_constituent_scope"

LAYOUT_SIDEBAR = "Sidebar Cockpit"
LAYOUT_TOPBAR = "Top Bar + Tabs"
LAYOUT_SPLIT = "Split-Screen"
LAYOUT_BENTO = "Bento Grid"
LAYOUT_OPTIONS = [LAYOUT_SIDEBAR, LAYOUT_TOPBAR, LAYOUT_SPLIT, LAYOUT_BENTO]
DEFAULT_LAYOUT = LAYOUT_SIDEBAR


def init_state() -> None:
    """Create default session_state entries on first run."""
    st.session_state.setdefault(ETF_RESULT, None)
    st.session_state.setdefault(HOLDINGS_DATA, None)
    st.session_state.setdefault(CONSTITUENTS_RESULT, None)
    st.session_state.setdefault(ACTIVE_LAYOUT, DEFAULT_LAYOUT)
    st.session_state.setdefault(ACTIVE_PALETTE, "Amber Gold")
    st.session_state.setdefault(CTRL_CATEGORY, "All")
    st.session_state.setdefault(CTRL_SYMBOL, "SPY")
    st.session_state.setdefault(CTRL_LOOKBACK, "YTD")
    st.session_state.setdefault(CTRL_DATE_START, None)
    st.session_state.setdefault(CTRL_DATE_END, None)
    st.session_state.setdefault(CTRL_DATE_CUSTOM, False)
    st.session_state.setdefault(CTRL_SCOPE, "Top 50")


# --- Active layout & shared controls -----------------------------------------

def get_active_layout() -> str:
    val = st.session_state.get(ACTIVE_LAYOUT, DEFAULT_LAYOUT)
    return val if val in LAYOUT_OPTIONS else DEFAULT_LAYOUT


def set_active_layout(layout: str) -> None:
    if layout in LAYOUT_OPTIONS:
        st.session_state[ACTIVE_LAYOUT] = layout


def get_active_palette(default: str = "Amber Gold") -> str:
    return str(st.session_state.get(ACTIVE_PALETTE, default))


def set_active_palette(palette: str) -> None:
    st.session_state[ACTIVE_PALETTE] = palette


def get_control(key: str, default: object = None) -> object:
    return st.session_state.get(key, default)


def set_control(key: str, value: object) -> None:
    st.session_state[key] = value


# --- ETF overview result -----------------------------------------------------

def set_etf_result(payload: dict) -> None:
    """Store loaded ETF analysis payload."""
    st.session_state[ETF_RESULT] = payload


def get_etf_result() -> dict | None:
    """Return the currently stored ETF analysis payload, or None."""
    return st.session_state.get(ETF_RESULT)


def etf_data_is_stale(
    symbol: str,
    lookback: str,
    start: date | None = None,
    end: date | None = None,
) -> bool:
    """True if ETF selection, lookback, or date range changed since last run."""
    data = get_etf_result()
    if data is None:
        return False
    if (
        str(data.get("symbol", "")).upper() != str(symbol).upper()
        or data.get("lookback") != lookback
    ):
        return True
    if lookback == "Custom" and start is not None and end is not None:
        return data.get("date_start") != start or data.get("date_end") != end
    return False


# --- Raw ETF holdings data ---------------------------------------------------

def set_holdings_data(payload: dict) -> None:
    """Store fetched raw holdings payload for the selected ETF."""
    st.session_state[HOLDINGS_DATA] = payload


def get_holdings_data() -> dict | None:
    """Return the cached holdings payload, or None."""
    return st.session_state.get(HOLDINGS_DATA)


# --- Priced constituent analytics result -------------------------------------

def set_constituents_result(payload: dict) -> None:
    """Store priced constituent performance and contribution analytics payload."""
    st.session_state[CONSTITUENTS_RESULT] = payload


def get_constituents_result() -> dict | None:
    """Return the stored constituent analytics payload, or None."""
    return st.session_state.get(CONSTITUENTS_RESULT)


def constituents_data_is_stale(
    symbol: str,
    lookback: str,
    scope: str,
    start: date | None = None,
    end: date | None = None,
) -> bool:
    """True if ETF, lookback, date range, or holdings scope changed since last run."""
    data = get_constituents_result()
    if data is None:
        return False
    if (
        str(data.get("symbol", "")).upper() != str(symbol).upper()
        or data.get("lookback") != lookback
        or data.get("scope") != scope
    ):
        return True
    if lookback == "Custom" and start is not None and end is not None:
        return data.get("date_start") != start or data.get("date_end") != end
    return False


def clear_constituents_result() -> None:
    """Clear stored constituent analytics payload."""
    st.session_state[CONSTITUENTS_RESULT] = None
