# F04 — Log viewer page

## Status
Not implemented.

## Dependencies
- F01 (Multi-page navigation) — this page is registered via `st.navigation()` in `app.py`.

## What this feature does

A dedicated page that displays the contents of `app.log` in the browser, so the user can inspect warnings and errors without SSH access to the server. Features:

- Most-recent log entries shown first
- Level filter (INFO / WARNING / ERROR) via multiselect with coloured icons
- Multi-line log entry grouping (continuation lines without a level tag are attached to the preceding entry)
- Refresh button (reruns the page to reload the file)
- Clear log button (truncates the file)

## Implementation

Create `pages/log.py`:

```python
import os
import streamlit as st

LOG_FILE = "app.log"

st.title(":material/article: App Log")
st.caption("Live view of `app.log`. Most recent entries at the top.")

col_refresh, col_clear, _ = st.columns([1, 1, 6])

with col_refresh:
    if st.button(":material/refresh: Refresh", width="stretch"):
        st.rerun()

with col_clear:
    if st.button(":material/delete: Clear log", width="stretch"):
        try:
            open(LOG_FILE, "w").close()
            st.success("Log cleared.")
            st.rerun()
        except Exception as e:
            st.error(f"Could not clear log: {e}")

st.markdown("---")

# ── Level filter ──────────────────────────────────────────────────────────────
selected_levels = st.multiselect(
    "Filter by level",
    options=["INFO", "WARNING", "ERROR"],
    default=["INFO", "WARNING", "ERROR"],
    format_func=lambda l: {"INFO": "🟢 INFO", "WARNING": "🟡 WARNING", "ERROR": "🔴 ERROR"}[l],
)

st.markdown("---")

if not os.path.exists(LOG_FILE):
    st.info("No log file found yet. The log is created when the app first writes an entry.")
else:
    with open(LOG_FILE, "r", encoding="utf-8") as f:
        lines = f.readlines()

    if not lines:
        st.info("Log is empty.")
    else:
        def _level(line: str):
            if "[ERROR]" in line:
                return "ERROR"
            if "[WARNING]" in line:
                return "WARNING"
            if "[INFO]" in line:
                return "INFO"
            return None

        def _level_icon(level: str) -> str:
            return {"INFO": "🟢", "WARNING": "🟡", "ERROR": "🔴"}.get(level, "⚪")

        # Group lines into multi-line entries.
        # A new entry starts when a line has a recognised level tag.
        # Continuation lines (no tag) belong to the preceding entry.
        entries = []  # list of [level, text]
        for line in lines:
            lvl = _level(line)
            if lvl is not None:
                entries.append([lvl, line])
            elif entries:
                entries[-1][1] += line

        # Filter and reverse (most recent first)
        filtered = [e for e in entries if e[0] in selected_levels]
        filtered = list(reversed(filtered))

        if not filtered:
            st.info("No log entries match the selected levels.")
        else:
            st.caption(f"Showing {len(filtered)} of {len(entries)} entries.")
            log_text = "".join(f"{_level_icon(lvl)}  {text}" for lvl, text in filtered)
            st.code(log_text, language=None)
```

## Notes
- No new dependencies on `src/` modules — reads `app.log` directly.
- The log format written by `src/core.py` is `%(asctime)s [%(levelname)s] %(message)s`, so level detection looks for `[INFO]`, `[WARNING]`, `[ERROR]` substrings.
- Multi-line entries occur when the logger logs a message containing newlines (e.g. SQL strings). The grouping logic keeps them together.
