# F16 — Material icons and visual polish

## Status
Not implemented.

## Dependencies
- None.

## What this feature does

Replace plain emoji characters used throughout the UI with Streamlit's `:material/icon_name:` icon syntax. This gives a consistent, professional look that adapts to light/dark mode and scales properly.

Additionally, add the Streamlit running indicator suppression and use `width="stretch"` on buttons for consistent layout.

---

## Icon replacement map

| Current (emoji) | Replacement (material icon) | Location |
|---|---|---|
| `📊` (page icon) | `:material/analytics:` | `st.set_page_config` in `app.py` |
| `📊 AI Data Assistant` | `:material/analytics: OFL Running Analysis` | `st.title` |
| `⚙️` (config page icon) | `:material/settings:` | `st.set_page_config` in `pages/config.py` |
| `⚙️ Configuration` | `:material/settings: Configuration` | `st.title` |
| `🗑️ Clear conversation` | `:material/delete_sweep: Clear conversation` | sidebar button in chat |
| `Generate chart` | `:material/bar_chart: Generate chart` | chart on-demand button |
| `SQL` (expander) | `:material/code: SQL` | SQL expander in chat |
| `Pre-defined queries` | `:material/star: Pre-defined queries` | sidebar expander |
| `Prompt history (N)` | `:material/history: Prompt history (N)` | sidebar expander |
| `Schema` | `:material/table: Schema` | sidebar expander |
| `📝 Modified` badge | `:material/edit: **Modified**` | Config expanders |
| `✅ Original` badge | `:material/check_circle: Original` | Config expanders |
| `Save` button | `:material/save: Save` | Config save buttons |
| `Revert` button | `:material/restart_alt: Revert to original` | Config revert buttons |
| `📁 Data Management` | `st.subheader("Data Upload")` | Config section header |
| `🤖 AI Model` | `st.subheader("Model")` | Config section header |
| `📝 Prompt Configuration` | `st.subheader("Prompts")` | Config section header |
| `🔍 Pre-defined Queries` | `st.subheader("Pre-defined Queries")` | Config section header |
| `📊 Data Dictionary` | `st.subheader("Data Dictionary")` | Config section header |
| `💾 Save Data Dictionary` | `:material/save: Save` | Data dict save button |
| `🔄 Revert to Default` | `:material/restart_alt: Revert to original` | Data dict revert button |
| `🔒 AI Data Assistant` (login) | `:material/lock: OFL Running Analysis` | login title |

---

## Hide Streamlit running indicator

Add the following line to `app.py` immediately after `st.set_page_config()`:

```python
st.html("<style>[data-testid='stStatusWidget'] { display: none; }</style>")
```

This hides the spinning animation in the top-right corner that appears during reruns — it can be distracting in a chat interface.

---

## Button width consistency

Replace `use_container_width=True` on buttons with `width="stretch"` (the modern Streamlit API):

```python
# Old
st.button("Save", use_container_width=True)

# New
st.button(":material/save: Save", width="stretch")
```

`width="stretch"` requires Streamlit ≥ 1.40. Check `requirements.txt` — if Streamlit is pinned to an older version, update it or keep `use_container_width=True` as a fallback.

---

## Notes
- Material icons use the syntax `:material/icon_name:` where `icon_name` is a snake_case Google Material icon name.
- Common icons used: `analytics`, `chat`, `settings`, `manage_search`, `article`, `lock`, `delete_sweep`, `bar_chart`, `code`, `star`, `history`, `table`, `edit`, `check_circle`, `save`, `restart_alt`, `upload_file`, `download`, `play_arrow`, `close`, `refresh`, `delete`, `lightbulb`, `smart_toy`, `picture_as_pdf`, `error`.
- Full icon list: https://fonts.google.com/icons
- This is a cosmetic change only — no logic changes required.
