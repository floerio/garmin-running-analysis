# F16 — Material icons and visual polish

## Status
Not implemented.

## Dependencies
- None.

## What this feature does

Replace plain emoji characters used throughout the UI with Streamlit's `:material/icon_name:` icon
syntax. This gives a consistent, professional look that adapts to light/dark mode and scales properly.

Additionally:
- Add the Streamlit running indicator suppression to `app.py`
- Replace `use_container_width=True` on buttons with `width="stretch"` (modern API)
- Replace `st.header()` with `st.subheader()` in `pages/config.py` (reference project convention)

---

## Icon replacement map

Work through each file below. Every occurrence in the file is listed.

### `app.py`

| Current | Replacement |
|---|---|
| `page_icon="📊"` | `page_icon=":material/analytics:"` |
| `st.title(":material/analytics: OFL Running Analysis")` | `st.title(":material/analytics: Garmin Running Analysis")` |
| `st.button("🗑️ Clear conversation")` | `st.button(":material/delete_sweep: Clear conversation")` |
| `st.markdown("💬 **Chat Mode** \`ON\`")` | `st.markdown(":material/chat: **Chat Mode** \`ON\`")` |
| `st.markdown("⚪ **Chat Mode** \`OFF\`")` | `st.markdown(":material/chat: **Chat Mode** \`OFF\`")` |
| `with st.expander("Pre-defined queries", ...)` | `with st.expander(":material/star: Pre-defined queries", ...)` |
| `with st.expander(f"Prompt history ({len(prompt_history)})", ...)` | `with st.expander(f":material/history: Prompt history ({len(prompt_history)})", ...)` |
| `with st.expander("Schema")` | `with st.expander(":material/table: Schema")` |
| `st.button("📊 Generate chart", ...)` (×2) | `st.button(":material/bar_chart: Generate chart", ...)` |
| `with st.expander("SQL", ...)` | `with st.expander(":material/code: SQL", ...)` |
| `st.download_button(label="📄 Export as PDF", ...)` | `st.download_button(label=":material/picture_as_pdf: Export as PDF", ...)` |
| `"💡 Follow-up suggestions:"` | `":material/lightbulb: Suggested follow-up questions:"` |

### `pages/config.py`

Replace all `st.header(...)` calls with `st.subheader(...)` and update the text:

| Current | Replacement |
|---|---|
| `st.title("⚙️ Configuration")` | `st.title(":material/settings: Configuration")` |
| `page_icon="⚙️"` | `page_icon=":material/settings:"` |
| `st.header("🤖 AI Model")` | `st.subheader("Model")` |
| `st.header("📊 Chart Generation")` | `st.subheader("Chart Generation")` |
| `st.header("💡 Follow-up Suggestions")` | `st.subheader("Follow-up Suggestions")` |
| `st.header("💬 Chat Mode")` | `st.subheader("Chat Mode")` |
| `st.header("📁 Data Management")` | `st.subheader("Data Upload")` |
| `st.header("📝 Prompt Configuration")` | `st.subheader("Prompts")` |
| `st.header("🔍 Pre-defined Queries")` | `st.subheader("Pre-defined Queries")` |
| `st.header(f"📝 Data Dictionary — {dd_badge}")` | `st.subheader("Data Dictionary")` (badge moves inside expander label — see below) |
| `st.header(f"📖 Business Glossary — {bg_badge}")` | `st.subheader("Business Glossary")` (same) |
| `"📝 **Modified**"` badge | `":material/edit: **Modified**"` |
| `"✅ Original"` badge | `":material/check_circle: Original"` |
| `st.button("Save", ...)` | `st.button(":material/save: Save", ...)` |
| `st.button("Revert", ...)` | `st.button(":material/restart_alt: Revert to original", ...)` |
| `st.button("▶️ Run", ...)` (query editor in config) | `st.button(":material/play_arrow: Run", ...)` |
| `st.button("📥 Download Current Data", ...)` | `st.button(":material/download: Download current data", ...)` |

### `pages/sql_browser.py`

| Current | Replacement |
|---|---|
| `page_icon="🔍"` | `page_icon=":material/manage_search:"` |
| `st.title("🔍 SQL Browser")` | `st.title(":material/manage_search: SQL Browser")` |
| `st.button("▶️ Run", ...)` | `st.button(":material/play_arrow: Run", ...)` |
| `st.button("✖️ Clear", ...)` | `st.button(":material/close: Clear", ...)` |
| `st.download_button(label="⬇️ Download as CSV", ...)` | `st.download_button(label=":material/download: Download as CSV", ...)` |
| `st.markdown("### 📋 Schema")` | `st.markdown("### :material/table: Schema")` |
| `st.markdown("### 💡 Sample queries")` | `st.markdown("### :material/lightbulb: Sample queries")` |

### `pages/log.py`

| Current | Replacement |
|---|---|
| `page_icon="📋"` | `page_icon=":material/article:"` |
| `st.title("📋 App Log")` | `st.title(":material/article: App Log")` |
| `st.button("🔄 Refresh", ...)` | `st.button(":material/refresh: Refresh", ...)` |
| `st.button("🗑️ Clear log", ...)` | `st.button(":material/delete: Clear log", ...)` |

---

## Badge pattern for expanders (Data Dictionary, Business Glossary)

Currently `pages/config.py` puts the modified badge in the `st.header()` title above the expander.
After this change the section uses `st.subheader()` and the badge belongs in the expander label:

```python
# Before
st.header(f"📝 Data Dictionary — {'📝 **Modified**' if dd_modified else '✅ Original'}")
with st.expander("...", expanded=False):
    ...

# After
dd_badge = ":material/edit: **Modified**" if dd_modified else ":material/check_circle: Original"
st.subheader("Data Dictionary")
with st.expander(f"**Data dictionary** — {dd_badge}", expanded=False):
    ...
```

This matches the pattern already used for prompts and query editors in `pages/config.py`.

---

## Hide Streamlit running indicator

Add this line to `app.py` immediately after `st.set_page_config()`:

```python
st.html("<style>[data-testid='stStatusWidget'] { display: none; }</style>")
```

---

## Button width consistency

Replace all `use_container_width=True` on buttons with `width="stretch"`:

```python
# Before
st.button("Save", key=f"save_{name}", use_container_width=True)

# After
st.button(":material/save: Save", key=f"save_{name}", width="stretch")
```

`width="stretch"` requires Streamlit ≥ 1.40. Check `requirements.txt` before applying — if pinned
below 1.40, keep `use_container_width=True`.

---

## Notes
- Material icon syntax: `:material/icon_name:` where `icon_name` is snake_case (Google Material Symbols).
- Icons used in this change: `analytics`, `settings`, `manage_search`, `article`, `lock`,
  `delete_sweep`, `delete`, `bar_chart`, `code`, `star`, `history`, `table`, `edit`,
  `check_circle`, `save`, `restart_alt`, `upload_file`, `download`, `play_arrow`, `close`,
  `refresh`, `lightbulb`, `picture_as_pdf`, `chat`.
- Full icon reference: https://fonts.google.com/icons
- This is a cosmetic change only — no logic changes required.
- After F01 (st.navigation), the page icons in `st.set_page_config` are superseded by the icons
  in the `st.Page(...)` calls in `app.py`. Apply the same material icons there.
