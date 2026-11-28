"""Shared Persian/English interface helpers for Streamlit studio pages."""
import streamlit as st


def setup_language():
    """Render a shared language selector and return the selected locale."""
    if "ui_lang" not in st.session_state:
        st.session_state.ui_lang = "fa"
    st.sidebar.selectbox(
        "زبان محیط / Interface language",
        ["fa", "en"],
        format_func=lambda value: "فارسی" if value == "fa" else "English",
        key="ui_lang",
    )
    return st.session_state.ui_lang


def tr(persian, english):
    """Return a page label in the currently selected interface language."""
    return english if st.session_state.get("ui_lang", "fa") == "en" else persian
