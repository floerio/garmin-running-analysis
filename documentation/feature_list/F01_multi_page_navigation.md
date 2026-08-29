# F01 — Multi-page navigation with `st.navigation`

## Status
Not implemented.

## Dependencies
- F02 (Login page) — `st.navigation` is the mechanism that serves the login page when unauthenticated.

## What this feature does

Currently `app.py` is the monolithic chat page and `pages/config.py` is a second page discovered automatically by Streamlit's legacy multi-page mechanism.

This feature replaces that with Streamlit's explicit `st.navigation()` API, which gives full control over:
- Which pages appear in the nav bar
- What icons and titles they have
- Whether the nav bar is shown at all (e.g. hidden on the login page)
- The order of pages

The resulting navigation has 4 pages:
1. **Chat** — the main chat interface (moved from `app.py` into `pages/chat.py`)
2. **Configuration** — existing `pages/config.py` (unchanged in content)
3. **SQL Browser** — new page (see F03)
4. **Log** — new page (see F04)

When the user is **not authenticated**, only the login page is served, with the nav bar hidden.

## Current structure

```
app.py                  ← monolithic: password gate + chat UI + session setup
pages/
  config.py             ← config page (has its own duplicate password gate)
```

## Target structure

```
app.py                  ← thin orchestrator only: auth check, startup cache, st.navigation()
pages/
  chat.py               ← all chat UI logic (moved from app.py)
  config.py             ← config page (password gate removed, handled by app.py)
  sql_browser.py        ← new (F03)
  log.py                ← new (F04)
  login.py              ← new (F02)
```

## Implementation

### Step 1 — Create `pages/chat.py`

Move all chat-related code from `app.py` into `pages/chat.py`. This includes:
- `st.title(...)` and `st.caption(...)`
- Session state defaults (`history`, `generate_chart`, `prompt_prefill`, `prompt_history`, `queries`, `selected_model`)
- The sidebar block
- `_render_chart_button()`
- The history rendering loop
- The new-question block (chat input + pipeline)
- `add_to_prompt_history()` call

`pages/chat.py` reads shared state set by `app.py` from `st.session_state`:
- `st.session_state["schema"]`
- `st.session_state["schema_df"]`
- `st.session_state["available_models"]`
- `st.session_state["prompts"]`
- `st.session_state["queries"]`

### Step 2 — Rewrite `app.py` as thin orchestrator

`app.py` becomes responsible only for:
1. `st.set_page_config()`
2. Hide the Streamlit running indicator with `st.html()`
3. Auth check
4. One-time startup: `@st.cache_resource` for parquet + schema + model list
5. Load prompts, queries into `st.session_state` if not already present
6. Call `st.navigation()` and `pages.run()`

```python
import os
import matplotlib
matplotlib.use("Agg")

import streamlit as st
from src import core, prompt_manager, data_dictionary_manager, business_glossary_manager, query_manager

st.set_page_config(page_title="Garmin Running Analysis", page_icon=":material/analytics:", layout="wide")

# Hide the Streamlit running indicator
st.html("<style>[data-testid='stStatusWidget'] { display: none; }</style>")

# ── Auth check ────────────────────────────────────────────────────────────────
app_password = os.getenv("APP_PASSWORD")
authenticated = not app_password or st.session_state.get("authenticated", False)

if authenticated:
    @st.cache_resource(show_spinner="Preparing data...")
    def setup():
        core.ensure_parquet()
        return core.get_schema(), core.get_schema_df()

    @st.cache_resource(show_spinner="Loading models...")
    def load_models() -> list[str]:
        return core.get_available_models()

    schema, schema_df = setup()
    available_models = load_models()

    if "prompts" not in st.session_state:
        prompts = prompt_manager.load_all()
        prompts["data_dictionary"] = data_dictionary_manager.load()
        prompts["business_glossary"] = business_glossary_manager.load()
        st.session_state["prompts"] = prompts

    if "data_dictionary" not in st.session_state:
        st.session_state["data_dictionary"] = data_dictionary_manager.load()

    if "business_glossary" not in st.session_state:
        st.session_state["business_glossary"] = business_glossary_manager.load()

    if "queries" not in st.session_state:
        st.session_state["queries"] = query_manager.load_all()

    st.session_state["schema"] = schema
    st.session_state["schema_df"] = schema_df
    st.session_state["available_models"] = available_models

    pages = st.navigation([
        st.Page("pages/chat.py",   title="Chat",          icon=":material/chat:"),
        st.Page("pages/config.py", title="Configuration", icon=":material/settings:"),
        st.Page("pages/sql_browser.py", title="SQL Browser", icon=":material/manage_search:"),
        st.Page("pages/log.py",    title="Log",           icon=":material/article:"),
    ])
else:
    pages = st.navigation(
        [st.Page("pages/login.py", title="Login", icon=":material/lock:")],
        position="hidden",
    )

pages.run()
```

### Step 3 — Remove the password gate from `pages/config.py`

Once `app.py` handles auth and only serves pages to authenticated users, the duplicate `check_password()` function and call at the top of `pages/config.py` must be removed.

Also remove `st.set_page_config()` from `pages/config.py` — it must only exist in `app.py`.

### Step 4 — Remove `pages/chat.py` from legacy discovery

Streamlit's legacy multi-page system auto-discovers files in `pages/`. With `st.navigation()` taking over, this is no longer an issue — `st.navigation()` takes explicit control.

## Notes
- `st.cache_resource` objects (setup, load_models) live in `app.py` — they run once per server process, not per page navigation.
- All pages access shared data via `st.session_state` — no imports from `app.py`.
- In our repo the function is already called `get_available_models()` in `src/core.py` (not `list_models()` as in the reference). Use `core.get_available_models()` everywhere.
