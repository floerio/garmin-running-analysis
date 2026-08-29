# F14 — `format_result_for_prompt()` with truncation note

## Status
Not implemented.

## Dependencies
- None.

## What this feature does

Currently, when passing query results to the LLM (for answer formulation, chart generation, follow-up suggestions), the full DataFrame is converted with `df.to_string(index=False)` and passed directly. For large result sets, this can exceed the LLM's context window or waste tokens on rows the LLM doesn't need.

This feature adds a `format_result_for_prompt()` function to `src/core.py` that:
1. Returns the full result as a text table if it has ≤ 200 rows.
2. Truncates to the first 200 rows and appends an explicit note if larger, so the LLM knows it is seeing a partial result.
3. Returns `"No results found."` for empty DataFrames.

The function is then used consistently everywhere a DataFrame is passed to an LLM prompt.

## Implementation

### Add to `src/core.py`

```python
LLM_RESULT_ROW_LIMIT = 200

def format_result_for_prompt(df: pd.DataFrame) -> str:
    """Format a query result DataFrame as a text table for injection into LLM prompts.

    Truncates to LLM_RESULT_ROW_LIMIT rows and appends a note when the result
    is larger, so the LLM is aware it is seeing a partial result.
    """
    if df.empty:
        return "No results found."
    if len(df) <= LLM_RESULT_ROW_LIMIT:
        return df.to_string(index=False)
    truncated = df.head(LLM_RESULT_ROW_LIMIT).to_string(index=False)
    return (
        f"{truncated}\n\n"
        f"[Note: the AI summary is based on the first {LLM_RESULT_ROW_LIMIT} of {len(df)} rows. "
        "The full result is shown in the data table below.]"
    )
```

### Update call sites in `app.py` (or `pages/chat.py` after F01)

Replace every occurrence of `df.to_string(index=False)` or equivalent that is passed to an LLM function with `core.format_result_for_prompt(df)`.

Affected call sites (search for `to_string` and `result_str` in `app.py` and `src/core.py`):

1. **Answer formulation** — when building the `result_str` argument for `formulate_answer()`.
2. **Chart generation** — when building the result string for `generate_chart_code()`.
3. **Follow-up suggestions** (F06) — when building the result string for `generate_followup_suggestions()`.
4. **Intent classification** (F05) — when building `last_result_str` for `classify_intent()`.
5. **Follow-up answer** (F05) — when building `last_result_str` for the FOLLOWUP branch.

### Update `src/core.py` — `format_history_for_prompt()`

The existing `format_history_for_prompt()` in `src/core.py` includes `item['df'].head(3).to_string(index=False)` as a result preview. This is already truncated to 3 rows and is fine as-is.

## Notes
- The 200-row limit is a constant (`LLM_RESULT_ROW_LIMIT`) defined at module level so it is easy to tune.
- The truncation note is intentionally included in the prompt text, not just in the UI — the LLM needs to know the data is partial so it doesn't overclaim in its answer (e.g. "here are all 350 runs" when it only saw 200).
- The full DataFrame is still shown to the user in `st.dataframe()` — only the LLM prompt is truncated.
