# F10 — View/Edit tabs for Data Dictionary (and Business Glossary)

## Status
Not implemented.

## Dependencies
- F09 (Searchable text viewer) — the View tab uses `searchable_text()`.
- F08 (Business Glossary) — the same tab pattern applies to both Data Dictionary and Business Glossary.

## What this feature does

Currently the Data Dictionary section in `pages/config.py` shows only a plain `st.text_area` editor. This feature adds two tabs inside the expander:

- **View & Search** tab — renders the current text in the searchable viewer (read-only, with search/highlight)
- **Edit** tab — the existing text area + Save / Revert buttons

This makes it easy to search and read the dictionary without accidentally editing it, and keeps the edit controls cleanly separated.

The same pattern is applied to the **Business Glossary** (F08) expander.

## Implementation

### Changes to `pages/config.py` — Data Dictionary section

Replace the current Data Dictionary expander content with:

```python
from src.searchable_text import searchable_text

# ... (expander setup unchanged) ...
with st.expander(f"**Data dictionary** — {dd_badge}", expanded=False):
    current_dd = st.session_state.get("data_dictionary", data_dictionary_manager.load())

    tab_view, tab_edit = st.tabs([":material/search: View & Search", ":material/edit: Edit"])

    with tab_view:
        searchable_text(current_dd, height=460, key="dd_viewer")

    with tab_edit:
        edited_dd = st.text_area(
            "Data dictionary text",
            value=current_dd,
            height=460,
            key="dd_editor",
            label_visibility="collapsed",
        )

        col_save, col_revert, _ = st.columns([1, 1, 4])

        with col_save:
            if st.button(":material/save: Save", key="save_dd", width="stretch"):
                data_dictionary_manager.save_user(edited_dd)
                st.session_state["data_dictionary"] = edited_dd
                st.session_state["prompts"]["data_dictionary"] = edited_dd
                st.success("Saved.")
                st.rerun()

        with col_revert:
            if dd_modified:
                if st.button(
                    ":material/restart_alt: Revert to original",
                    key="revert_dd",
                    width="stretch",
                ):
                    data_dictionary_manager.revert()
                    reverted = data_dictionary_manager.load()
                    st.session_state["data_dictionary"] = reverted
                    st.session_state["prompts"]["data_dictionary"] = reverted
                    st.success("Reverted to original.")
                    st.rerun()
```

### Changes to `pages/config.py` — current Data Dictionary editor

The current implementation in `pages/config.py` loads the data dictionary as a Python dict via `yaml`, serialises it back to YAML, and shows that in a text area. This should be simplified to treat the file as plain text (same as the prompt and query editors), because:

1. The `data_dictionary_manager.load()` already returns the file as a plain string.
2. Round-tripping through `yaml.dump()` can lose comments, ordering, and formatting.
3. The searchable viewer works with plain text, not dicts.

The simplified pattern (consistent with how prompts work):

```python
current_dd = st.session_state.get("data_dictionary", data_dictionary_manager.load())
# current_dd is already a string — use it directly in st.text_area
```

Remove the `import yaml` and `yaml.dump()` code from `pages/config.py`.

Also update `data_dictionary_manager.save_user()` to accept a plain string (it already does — no change needed).

## Notes
- The key for each `searchable_text()` call must be unique per page. Use `"dd_viewer"` for the data dictionary and `"bg_viewer"` for the business glossary.
- `st.tabs()` is a standard Streamlit widget, no extra dependencies needed.
- If F09 is not yet implemented, use a disabled `st.text_area` as a fallback for the View tab.
