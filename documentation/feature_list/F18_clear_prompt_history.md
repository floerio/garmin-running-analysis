# F18 — "Clear history" button in prompt history sidebar

## Status
Not implemented.

## Dependencies
- None (or F15 if `ui_utils` module is implemented first).

## What this feature does

Currently the prompt history sidebar expander shows a list of past questions but has no way to clear it from the UI. The user would have to manually delete `prompt_history.json`. This feature adds a "Clear history" button at the top of the prompt history expander that empties the list.

## Implementation

### Changes to the sidebar in `app.py` (or `pages/chat.py` after F01)

Find the prompt history expander block and add the clear button:

```python
with st.expander(f":material/history: Prompt history ({len(prompt_history)})", expanded=False):
    if not prompt_history:
        st.caption("No prompts yet.")
    else:
        if st.button(":material/delete_sweep: Clear history", width="stretch"):
            save_prompt_history([])           # or ui_utils.save_prompt_history([]) after F15
            st.session_state.prompt_history = []
            st.rerun()
        with st.container(height=300):
            for i, p in enumerate(prompt_history):
                if st.button(p, key=f"ph_{i}", width="stretch"):
                    st.session_state._chat_input_prefill = p   # or prompt_prefill before F19
                    st.rerun()
```

The clear button:
1. Calls `save_prompt_history([])` to persist the empty list to `prompt_history.json`.
2. Clears `st.session_state.prompt_history` so the sidebar updates immediately.
3. Calls `st.rerun()` to refresh the UI.

## Notes
- The button only appears when there is at least one history item (`if not prompt_history` branch has no button).
- `save_prompt_history` is the existing function in `app.py` — or `ui_utils.save_prompt_history` after F15 is implemented.
- `width="stretch"` requires Streamlit ≥ 1.40. Use `use_container_width=True` if on an older version.
