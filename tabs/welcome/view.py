"""Welcome / About content: intro and disclaimer."""

import streamlit as st


def render_about_content() -> None:
    """Render compact intro and educational disclaimer (used in header popover and Welcome tab)."""
    st.markdown(
        """
        ### About Demo ETF Analyzer
        Explore major **equity index ETFs**, inspect their risk/return profile, and uncover
        which underlying constituents added to or subtracted from performance.

        **Quick workflow**
        1. **Select an Equity Index ETF & Lookback Horizon** — Pick a US Broad Market, US GICS Sector, or International/EM index ETF, choose a Lookback Horizon (`1M`–`3Y`, default `YTD`), and click **Analyze ETF**.
        2. **Load Constituents & Return Attribution** — Choose a Holdings Scope (`Top 25`, `Top 50`, `Top 100`, or `All`) and click **Load Constituents** to inspect analyzed holdings, lookback-horizon returns, return contributions, treemaps, and risk/return charts.
        3. **Switch Layouts Live** — Use the header layout pills (`Sidebar Cockpit`, `Top Bar + Tabs`, `Split-Screen`, `Bento Grid`) to compare layouts without re-downloading data.
        """
    )

    st.warning(
        """
        **Disclaimer**

        This application is provided for **educational and demonstration purposes only**.
        Nothing shown here constitutes financial, investment, tax or legal advice, or a
        recommendation to buy or sell any security. Market data and ETF holdings come from
        third-party sources, may be delayed, incomplete or inaccurate, and are provided "as is"
        without warranty of any kind.
        **Do not use this app to make investment decisions.** Consult a qualified financial
        professional before making any investment.

        This application was built combining knowledge acquired through time, the use of LLMs and agentic coding tools.
        """,
        icon="⚠️",
    )


def render() -> None:
    st.header("Welcome 👋")
    render_about_content()
