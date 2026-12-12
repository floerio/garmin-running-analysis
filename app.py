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
    # Note: Not cached to ensure schema is always up-to-date with splits table
    def setup():
        # Data is now managed via Garmin Personal API sync (no CSV conversion)
        # Just verify Parquet files exist and get schema
        return core.get_schema(), core.get_schema_df()
    
    schema, schema_df = setup()
    
    # Check if data exists
    if not os.path.exists(core.PARQUET_FILE):
        st.warning("No data found. Please sync with Garmin Connect on the Configuration page.")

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
        st.Page("pages/run_explorer.py", title="Run Explorer", icon=":material/directions_run:"),
        st.Page("pages/track_management.py", title="Track Management", icon=":material/route:"),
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
