"""Garmin Running Analysis — app entry point.

Handles authentication, one-time startup (data + schema), and st.navigation().
All page logic lives in pages/*.py.
"""
import os
import matplotlib

matplotlib.use("Agg")  # headless backend — must be set before importing core (which imports pyplot)

import streamlit as st

from src import core
from src import prompt_manager
from src import data_dictionary_manager
from src import business_glossary_manager
from src import query_manager

st.set_page_config(
    page_title="Garmin Running Analysis",
    page_icon=":material/analytics:",
    layout="wide",
)

# Hide the Streamlit running indicator
st.html("<style>[data-testid='stStatusWidget'] { display: none; }</style>")

# ── Authentication ────────────────────────────────────────────────────────────
app_password = os.getenv("APP_PASSWORD")
authenticated = not app_password or st.session_state.get("authenticated", False)

if authenticated:
    # ── One-time startup: data + schema ──────────────────────────────────────
    @st.cache_resource(show_spinner="Preparing data...")
    def setup(splits_mtime: float):
        core.ensure_parquet()
        return core.get_schema(), core.get_schema_df()
    
    # Get splits file modification time to include in cache key
    # This ensures schema is regenerated when splits.parquet is created/modified
    splits_mtime = 0
    if os.path.exists(core.SPLITS_PARQUET_FILE):
        splits_mtime = os.path.getmtime(core.SPLITS_PARQUET_FILE)
    
    schema, schema_df = setup(splits_mtime)

    st.session_state["schema"] = schema
    st.session_state["schema_df"] = schema_df

    # ── Load prompts, queries (once per session) ──────────────────────────────
    if "prompts" not in st.session_state:
        _prompts = prompt_manager.load_all()
        _prompts["data_dictionary"] = data_dictionary_manager.load()
        _prompts["business_glossary"] = business_glossary_manager.load()
        st.session_state["prompts"] = _prompts

    if "queries" not in st.session_state:
        st.session_state["queries"] = query_manager.load_all()

    pages = st.navigation([
        st.Page("pages/chat.py",        title="Chat",          icon=":material/chat:"),
        st.Page("pages/config.py",      title="Configuration", icon=":material/settings:"),
        st.Page("pages/sql_browser.py", title="SQL Browser",   icon=":material/manage_search:"),
        st.Page("pages/log.py",         title="Log",           icon=":material/article:"),
    ])

else:
    # Unauthenticated — show only login page, nav bar hidden
    pages = st.navigation(
        [st.Page("pages/login.py", title="Login", icon=":material/lock:")],
        position="hidden",
    )

pages.run()
