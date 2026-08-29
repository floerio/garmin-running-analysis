# F15 — Shared UI utilities module (`src/ui_utils.py`)

## Status
Not implemented.

## Dependencies
- None. This is a prerequisite for F03 (SQL Browser) and F07 (PDF export).

## What this feature does

Currently, UI helper functions are scattered across `app.py` and duplicated between pages. This feature extracts all shared UI utility functions into a single module `src/ui_utils.py`.

The module consolidates:
1. **Prompt history persistence** — currently inline in `app.py` as `load_prompt_history()`, `save_prompt_history()`, `add_to_prompt_history()`
2. **SQL history persistence** — new, needed by F03
3. **PDF export** — new, needed by F07

## Implementation

Create `src/ui_utils.py`:

```python
"""Shared UI utilities for the AI Data Assistant.

Imported by pages/chat.py, pages/config.py, and pages/sql_browser.py.
Contains: prompt history persistence, SQL history persistence, PDF export.
"""
import io
import json
import os
import re
import textwrap

import streamlit as st

PROMPT_HISTORY_FILE = "prompt_history.json"


# ── Prompt history ────────────────────────────────────────────────────────────

def load_prompt_history() -> list[str]:
    """Load persisted prompt history from disk. Most recent first."""
    if not os.path.exists(PROMPT_HISTORY_FILE):
        return []
    try:
        with open(PROMPT_HISTORY_FILE, "r") as f:
            return json.load(f)
    except Exception:
        return []


def save_prompt_history(prompts: list[str]) -> None:
    """Persist prompt history to disk."""
    try:
        with open(PROMPT_HISTORY_FILE, "w") as f:
            json.dump(prompts, f, indent=2)
    except Exception:
        pass


def add_to_prompt_history(prompt: str) -> None:
    """Add a prompt to history (deduplicates, most recent first, max 100)."""
    prompts = load_prompt_history()
    prompts = [p for p in prompts if p != prompt]
    prompts.insert(0, prompt)
    prompts = prompts[:100]
    save_prompt_history(prompts)
    st.session_state.prompt_history = prompts


# ── SQL history ───────────────────────────────────────────────────────────────

SQL_HISTORY_FILE = "sql_history.json"
SQL_HISTORY_MAX = 50
_SQL_LABEL_MAX_CHARS = 80


def load_sql_history() -> list[str]:
    """Load persisted SQL history from disk. Most recent first."""
    if not os.path.exists(SQL_HISTORY_FILE):
        return []
    try:
        with open(SQL_HISTORY_FILE, "r") as f:
            return json.load(f)
    except Exception:
        return []


def save_sql_history(queries: list[str]) -> None:
    """Persist SQL history to disk."""
    try:
        with open(SQL_HISTORY_FILE, "w") as f:
            json.dump(queries, f, indent=2)
    except Exception:
        pass


def add_to_sql_history(sql: str) -> None:
    """Add a query to SQL history (deduplicates, most recent first, max 50)."""
    queries = load_sql_history()
    queries = [q for q in queries if q != sql]
    queries.insert(0, sql)
    queries = queries[:SQL_HISTORY_MAX]
    save_sql_history(queries)
    st.session_state.sql_history = queries


def sql_history_label(sql: str) -> str:
    """Return a single-line display label for a SQL query (truncated to 80 chars)."""
    single = " ".join(sql.split())
    if len(single) <= _SQL_LABEL_MAX_CHARS:
        return single
    return single[:_SQL_LABEL_MAX_CHARS].rstrip() + " …"


# ── PDF export ────────────────────────────────────────────────────────────────
# (Full implementation: see F07)
# build_pdf_export() and _md_to_flowables() go here.
```

## Migration: remove duplicate code from `app.py`

After creating `src/ui_utils.py`, update `app.py` (or `pages/chat.py` after F01):

1. Remove the three inline functions: `load_prompt_history()`, `save_prompt_history()`, `add_to_prompt_history()`.
2. Add import: `from src import ui_utils`
3. Replace all calls:
   - `load_prompt_history()` → `ui_utils.load_prompt_history()`
   - `save_prompt_history(...)` → `ui_utils.save_prompt_history(...)`
   - `add_to_prompt_history(...)` → `ui_utils.add_to_prompt_history(...)`

## Notes
- The `build_pdf_export()` and `_md_to_flowables()` functions (F07) are added to this same module. The full implementations are documented in F07.
- `reportlab` imports inside `build_pdf_export()` are lazy (inside the function body) so the module can be imported even if `reportlab` is not yet installed.
