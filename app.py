"""Demo ETF Analyzer - Streamlit entry point.

Run with:
    streamlit run app.py

Opens directly into the Equity Index ETF Analyzer with a live 4-layout switcher
and an About & Disclaimer popover in the header.
"""

import streamlit as st

from core import session, theme
from tabs.analyzer import render as render_analyzer
from tabs.welcome import render_about_content

APP_TITLE = "Demo ETF Analyzer"


def main() -> None:
    st.set_page_config(page_title=APP_TITLE, page_icon="📊", layout="wide")
    session.init_state()
    theme.inject_custom_css()

    col_left, col_center, col_right = st.columns(
        [1.35, 2.25, 0.9], vertical_alignment="center"
    )
    with col_left:
        with st.container(
            horizontal=True,
            vertical_alignment="center",
            gap="small",
            width="content",
        ):
            st.markdown(
                f'<div class="app-header-title">📊 {APP_TITLE}</div>',
                unsafe_allow_html=True,
                width="content",
            )
            with st.popover("ℹ️ About", width="content"):
                render_about_content()

    with col_center:
        with st.container(
            horizontal=True,
            horizontal_alignment="center",
            vertical_alignment="center",
            gap="small",
        ):
            st.markdown(
                '<span class="app-header-label">Layout</span>',
                unsafe_allow_html=True,
                width="content",
            )
            selected_layout = (
                st.segmented_control(
                    "Layout",
                    options=session.LAYOUT_OPTIONS,
                    default=session.get_active_layout(),
                    key="header_layout_switcher",
                    label_visibility="collapsed",
                    width="content",
                )
                or session.get_active_layout()
            )
            session.set_active_layout(selected_layout)

    with col_right:
        with st.container(
            horizontal=True,
            horizontal_alignment="right",
            vertical_alignment="center",
            gap="small",
        ):
            st.markdown(
                '<span class="app-header-label">Colors</span>',
                unsafe_allow_html=True,
                width="content",
            )
            saved_pal = session.get_active_palette(theme.DEFAULT_PALETTE)
            pal_idx = (
                theme.PALETTE_OPTIONS.index(saved_pal)
                if saved_pal in theme.PALETTE_OPTIONS
                else 0
            )
            selected_pal = st.selectbox(
                "Color Theme",
                options=theme.PALETTE_OPTIONS,
                index=pal_idx,
                key="header_palette_switcher",
                label_visibility="collapsed",
                width="stretch",
            )
            if selected_pal != saved_pal:
                session.set_active_palette(selected_pal)
                st.rerun()

    st.caption("Educational demo only — not investment advice.")
    st.divider()

    render_analyzer(layout=selected_layout)


if __name__ == "__main__":
    main()
