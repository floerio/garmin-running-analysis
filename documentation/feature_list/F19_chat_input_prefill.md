# F19 — Direct `st.chat_input` prefill

## Status
Not implemented.

## Dependencies
- None.

## What this feature does

Currently, when a user clicks a prompt history item or a pre-defined query, `app.py` sets `st.session_state.prompt_prefill` and replaces the chat input with a separate `st.text_input + Run button` row. This changes the input UX — the normal `st.chat_input` bar disappears and is replaced by a different widget.

This feature replaces that mechanism with direct prefilling of `st.chat_input` via Streamlit's session state widget value injection. The `st.chat_input` stays visible at all times; clicking a history item or query just populates it with the selected text, which the user can then edit and submit normally.

## How it works

Streamlit allows pre-seeding a widget's value by writing to `st.session_state["widget_key"]` **before** the widget is rendered. For `st.chat_input`, the widget is given an explicit `key=` and the prefill value is staged in a separate `_chat_input_prefill` key, then injected just before the widget renders.

## Implementation

### Changes to `app.py` (or `pages/chat.py` after F01)

**1. Add session state default:**
```python
st.session_state.setdefault("_chat_input_prefill", None)
```

**2. In the sidebar, when a history item or query is clicked, set the prefill staging key:**
```python
# Pre-defined queries
if st.button(query_text, key=f"query_{name}", width="stretch"):
    st.session_state._chat_input_prefill = query_text
    st.rerun()

# Prompt history
if st.button(p, key=f"ph_{i}", width="stretch"):
    st.session_state._chat_input_prefill = p
    st.rerun()
```

**3. Just before `st.chat_input` renders, inject the prefill into the widget's session state key and clear the staging key:**
```python
_prefill = st.session_state.pop("_chat_input_prefill", None)
if _prefill:
    st.session_state["chat_input_widget"] = _prefill

question = st.chat_input("Ask a question about your running data...", key="chat_input_widget")
```

`st.session_state.pop("_chat_input_prefill", None)` retrieves and removes the staging key in one step, so it only fires once per click (not on subsequent reruns).

**4. Remove the old prefill mechanism entirely:**
- Remove `if st.session_state.prompt_prefill:` block with `st.text_input + Run button`.
- Remove `st.session_state.prompt_prefill` usages.
- Remove `st.session_state.setdefault("prompt_prefill", None)`.

**5. Follow-up suggestions (F06) also use this mechanism:**
```python
# In _render_suggestions():
if selected:
    st.session_state._chat_input_prefill = selected
    st.session_state["suggestions"] = []
    st.rerun()
```

## Before and after

**Before:**
```python
# Clicking a history item sets prompt_prefill
# The chat page then renders a text_input+button instead of chat_input
if st.session_state.prompt_prefill:
    col1, col2 = st.columns([5, 1])
    with col1:
        edited = st.text_input("Edit and run", value=st.session_state.prompt_prefill, ...)
    with col2:
        if st.button("Run"):
            question = edited
else:
    question = st.chat_input(...)
```

**After:**
```python
# Clicking a history item stages _chat_input_prefill
# The chat input always renders; the staged value is injected before rendering
_prefill = st.session_state.pop("_chat_input_prefill", None)
if _prefill:
    st.session_state["chat_input_widget"] = _prefill

question = st.chat_input("Ask a question about your running data...", key="chat_input_widget")
```

## Notes
- The `key="chat_input_widget"` on `st.chat_input` is required for the session state injection to work.
- `st.session_state.pop("_chat_input_prefill", None)` is important — using `st.session_state._chat_input_prefill` without `pop` would cause the prefill to re-trigger on every rerun until it is manually cleared.
- The user can still edit the prefilled text before pressing Enter — the `st.chat_input` widget is fully editable.
- This mechanism also works for follow-up suggestion pills (F06), where the selected pill text is staged the same way.
