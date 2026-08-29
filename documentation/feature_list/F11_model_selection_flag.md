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

```python
from src import core

if core.MODEL_SELECTION_POSSIBLE:
    st.subheader("Model")
    st.caption("Select the LLM model to use for all queries. The list is fetched from the provider on app startup.")

    available_models = st.session_state.get("available_models", [core.MODEL])
    current_model = core.MODEL
    default_index = available_models.index(current_model) if current_model in available_models else 0

    selected_model = st.selectbox(
        "Model",
        options=available_models,
        index=default_index,
        label_visibility="collapsed",
    )

    if selected_model != current_model:
        core.MODEL = selected_model
        st.success(f"Model updated to **{selected_model}**")

    st.markdown("---")
```

When `MODEL_SELECTION_POSSIBLE` is False, this entire block is skipped.

### 3. Update sidebar in `pages/chat.py`

Currently `app.py` shows the model name in the sidebar. With `MODEL_SELECTION_POSSIBLE`, conditionally show it:

```python
with st.sidebar:
    if core.MODEL_SELECTION_POSSIBLE:
        st.caption(f"Current model: **{core.MODEL}**")
    st.markdown("---")
    ...
```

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
- The `load_models()` / `list_models()` function is still called at startup regardless of this flag (it's used to populate `available_models` in session state). This is fine — the startup cost is small and it keeps the code path consistent.
