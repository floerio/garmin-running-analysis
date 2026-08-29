# Feature Backlog — garmin-running-analysis

This document lists features compared against the reference project `kn-query-assistant`.
Each feature has a dedicated implementation file in this folder.

The files in this folder are written for a coding agent working **only** in this repository.
All source code, logic, and context needed for implementation is embedded in each file.

---

## Status key

| Symbol | Meaning |
|--------|---------|
| ✅ | Fully implemented — feature file can be deleted |
| ⚠️ | Partially implemented — see notes |
| ❌ | Not yet implemented |

---

## Feature List

| # | Feature | File | Effort | Status | Notes |
|---|---------|------|--------|--------|-------|
| 1 | Multi-page navigation with `st.navigation` | [F01_multi_page_navigation.md](F01_multi_page_navigation.md) | Medium | ❌ | Still uses legacy multi-page (`app.py` + `pages/`). No `st.navigation()` or `st.Page()` anywhere. |
| 2 | Dedicated Login page | [F02_login_page.md](F02_login_page.md) | Small | ❌ | No `pages/login.py`. Password gate is an inline `check_password()` in `ui_utils.py`, called at the top of each page. |
| 3 | SQL Browser page | [F03_sql_browser_page.md](F03_sql_browser_page.md) | Medium | ✅ | `pages/sql_browser.py` fully implemented with editor, sample queries, schema sidebar, and CSV download. |
| 4 | Log viewer page | [F04_log_viewer_page.md](F04_log_viewer_page.md) | Small | ✅ | `pages/log.py` fully implemented with level filtering, refresh, and clear. |
| 5 | Chat Mode with intent classification | [F05_chat_mode.md](F05_chat_mode.md) | Large | ✅ | `classify_intent()`, `formulate_followup_answer()`, `formulate_general_answer()` all in `src/core.py`; chat prompts in `prompts/chat_intent.md`, `chat_followup.md`, `chat_general.md`; toggle on Config page; status indicator in sidebar. |
| 6 | Follow-up question suggestions (pills) | [F06_followup_suggestions.md](F06_followup_suggestions.md) | Medium | ✅ | `generate_followup_suggestions()` in `src/core.py`; `suggest_followups.md` prompt; buttons rendered below last answer in `app.py`; toggle on Config page. |
| 7 | PDF export per conversation item | [F07_pdf_export.md](F07_pdf_export.md) | Large | ✅ | `build_pdf_export()` in `src/ui_utils.py`; download button on every history item in `app.py` (with error handling). Full markdown-to-PDF with tables, code blocks, charts. |
| 8 | Business Glossary | [F08_business_glossary.md](F08_business_glossary.md) | Medium | ✅ | `src/business_glossary_manager.py`, `business_glossary/default.md`, editor on Config page, injected into prompts via `{business_glossary}`. |
| 9 | Searchable text viewer component | [F09_searchable_text_viewer.md](F09_searchable_text_viewer.md) | Medium | ❌ | No `src/searchable_text.py` or any inline searchable viewer. Log viewer uses `st.code()` (no search). |
| 10 | View/Edit tabs for Data Dictionary | [F10_data_dictionary_tabs.md](F10_data_dictionary_tabs.md) | Small | ❌ | Config page shows only the raw text editor. No `st.tabs()` with a rendered view tab. |
| 11 | `MODEL_SELECTION_POSSIBLE` feature flag | [F11_model_selection_flag.md](F11_model_selection_flag.md) | Small | ✅ | `MODEL_SELECTION_POSSIBLE` in `src/core.py`; model selector in `pages/config.py` and sidebar label in `app.py` both guarded by flag. |
| 12 | ZIP file upload support | [F12_zip_upload.md](F12_zip_upload.md) | Small | ✅ | `extract_csv_from_zip()` and `save_uploaded_file_bytes()` added to `src/core.py`; uploader in `pages/config.py` accepts `.csv` and `.zip`, extracts before merging. |
| 13 | Automatic CSV backup on upload | ~~F13~~ | — | 🚫 | **Dropped.** This project uses `merge_data()` (incremental merge + dedup) rather than full replacement. The reference project's replace+backup strategy does not apply here. |
| 14 | `format_result_for_prompt()` with truncation | [F14_result_truncation.md](F14_result_truncation.md) | Small | ✅ | `format_result_for_prompt()` in `src/core.py` with `LLM_RESULT_ROW_LIMIT = 200` and a truncation note appended to the prompt. Used in all LLM calls. |
| 15 | Shared UI utilities module | [F15_ui_utils_module.md](F15_ui_utils_module.md) | Small | ✅ | `src/ui_utils.py` exists and is imported by both `app.py` and `pages/config.py`. Contains: prompt history, password gate, PDF export. |
| 16 | Material icons and visual polish | [F16_material_icons.md](F16_material_icons.md) | Small | ✅ | All emoji icons replaced with `:material/icon_name:` syntax across `app.py`, `pages/config.py`, `pages/sql_browser.py`, `pages/log.py`. `st.header` → `st.subheader` on Config page. `use_container_width=True` → `width="stretch"`. Running indicator hidden. |
| 17 | `.streamlit/config.toml` upload size | [F17_streamlit_config.md](F17_streamlit_config.md) | Trivial | ✅ | `.streamlit/config.toml` created with `maxUploadSize = 2048`. |
| 18 | "Clear history" button in prompt history | [F18_clear_prompt_history.md](F18_clear_prompt_history.md) | Trivial | ✅ | 🗑️ Clear history button added to prompt history expander in `app.py`. |
| 19 | Direct `st.chat_input` prefill | [F19_chat_input_prefill.md](F19_chat_input_prefill.md) | Small | ❌ | Still uses the `prompt_prefill` session state approach: `st.chat_input` is replaced by a `st.text_input + Run button` row when a prefill is set. The native `st.chat_input` key-injection approach is not implemented. |

---

## Summary

| Status | Count | Features |
|--------|-------|---------|
| ✅ Fully implemented | 13 | F03, F04, F05, F06, F07, F08, F11, F12, F14, F15, F16, F17, F18 |
| 🚫 Dropped | 1 | F13 (not applicable to this project) |
| ❌ Not implemented | 6 | F01, F02, F09, F10, F19 |

---

## Recommended implementation order (respects dependencies)

```
F19 → F10 → F09 → F02 → F01
```

- **F19** (small, no deps) — better chat_input prefill UX
- **F10** (small, no deps) — View/Edit tabs for data dictionary
- **F09** (medium, no deps) — searchable text viewer (improves F10 and log page)
- **F02** (small, no deps) — dedicated login page (prerequisite for F01)
- **F01** (medium, depends on F02) — st.navigation multi-page

---

## Files already deleted (implemented or dropped)

- `F03_sql_browser_page.md` — implemented
- `F04_log_viewer_page.md` — implemented
- `F05_chat_mode.md` — implemented
- `F06_followup_suggestions.md` — implemented
- `F07_pdf_export.md` — implemented
- `F08_business_glossary.md` — implemented
- `F13_csv_backup_on_upload.md` — dropped (not applicable, project uses merge/dedup)
- `F14_result_truncation.md` — implemented
- `F15_ui_utils_module.md` — implemented
- `F17_streamlit_config.md` — implemented
- `F18_clear_prompt_history.md` — implemented

---

## Project Context

- Main app entry point: `app.py` (Streamlit, chat UI)
- Config page: `pages/config.py`
- All shared LLM/DuckDB/chart logic: `src/core.py`
- Prompt management: `src/prompt_manager.py`
- Query management: `src/query_manager.py`
- Data dictionary management: `src/data_dictionary_manager.py`
- All LLM prompts: `prompts/*.md` (user overrides in `prompts/user/`)
- Data: `data.csv` → auto-converted to `data.parquet`
- Full project documentation: `documentation/PROJECT.md`
