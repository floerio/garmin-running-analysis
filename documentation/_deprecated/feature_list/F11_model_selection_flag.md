# F11 — `MODEL_SELECTION_POSSIBLE` feature flag

## Status
Not implemented.

## Dependencies
- None.

## What this feature does

Currently the model selector dropdown on the Config page is always visible. This feature adds an environment variable flag `MODEL_SELECTION_POSSIBLE` that controls whether the model selector is shown.

When `MODEL_SELECTION_POSSIBLE=true` (case-insensitive), the model selector dropdown is shown on the Config page and the user can switch models at runtime.

When `MODEL_SELECTION_POSSIBLE` is unset, empty, or any value other than `true`, the dropdown is hidden. The model is read silently from the `OPENAI_MODEL` env var and the user sees no model selection UI.

This allows the same codebase to be deployed in two contexts:
- **Developer/admin mode** (`MODEL_SELECTION_POSSIBLE=true`): model selection is visible.
- **End-user mode** (flag unset): the model is fixed by the operator, not exposed to the user.

## Implementation

### 1. Add the flag to `src/core.py`

```python
MODEL_SELECTION_POSSIBLE = os.getenv("MODEL_SELECTION_POSSIBLE", "").strip().lower() == "true"
```

Add this line directly after the existing `MODEL = ...` line.

### 2. Update `pages/config.py` — wrap the model selector

Our repo uses `st.session_state.selected_model` (not a `core.MODEL` mutation) to track the active
model. Keep that pattern — just guard the whole block with the flag:

```python
from src import core

if core.MODEL_SELECTION_POSSIBLE:
    st.header("🤖 AI Model")
    st.caption("Select the LLM to use for SQL generation and answering.")

    if "selected_model" not in st.session_state:
        st.session_state.selected_model = core.MODEL

    available_models = fetch_models()  # existing @st.cache_data call already in config.py
    default_idx = (
        available_models.index(st.session_state.selected_model)
        if st.session_state.selected_model in available_models
        else 0
    )
    st.session_state.selected_model = st.selectbox(
        "Select the LLM to use for SQL generation and answering.",
        options=available_models,
        index=default_idx,
    )

    st.markdown("---")
```

When `MODEL_SELECTION_POSSIBLE` is False, this entire block is skipped.

### 3. Update sidebar in `app.py`

Currently `app.py` always shows the model name in the sidebar. Guard it:

```python
with st.sidebar:
    if core.MODEL_SELECTION_POSSIBLE:
        st.markdown(f"**Model:** `{st.session_state.selected_model}`")
        st.markdown("---")
    ...
```

After F01 (st.navigation), the sidebar moves to `pages/chat.py` — apply the same guard there.

### 4. Update `.env` / documentation

Add the flag (commented out by default) to any `.env_example` or README:

```
# Set to true to show the model selection dropdown on the Config page.
# When unset, the model is fixed by OPENAI_MODEL and not exposed in the UI.
# MODEL_SELECTION_POSSIBLE=true
```

## Notes
- The flag is read once at module import time — changing it requires restarting the app.
- When the flag is off, `core.MODEL` is still used for all LLM calls — only the UI is hidden.
- In our repo the model-fetch function is `get_available_models()` (not `list_models()`). No rename needed.
- `get_available_models()` is still called at startup regardless of this flag — the cost is small and it keeps the code path consistent.
- After F01 (st.navigation), the sidebar model label moves to `pages/chat.py`.
