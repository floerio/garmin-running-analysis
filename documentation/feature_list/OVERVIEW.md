# Feature Backlog — ofl-running-analysis

This document lists features that exist in a reference project and are not yet implemented here.
Each feature has a dedicated implementation file in this folder.

The files in this folder are written for a coding agent working **only** in this repository.
All source code, logic, and context needed for implementation is embedded in each file.

---

## Feature List

| # | Feature | File | Effort |
|---|---------|------|--------|
| 1 | Multi-page navigation with `st.navigation` | [F01_multi_page_navigation.md](F01_multi_page_navigation.md) | Medium |
| 2 | Dedicated Login page | [F02_login_page.md](F02_login_page.md) | Small |
| 3 | SQL Browser page | [F03_sql_browser_page.md](F03_sql_browser_page.md) | Medium |
| 4 | Log viewer page | [F04_log_viewer_page.md](F04_log_viewer_page.md) | Small |
| 5 | Chat Mode with intent classification | [F05_chat_mode.md](F05_chat_mode.md) | Large |
| 6 | Follow-up question suggestions (pills) | [F06_followup_suggestions.md](F06_followup_suggestions.md) | Medium |
| 7 | PDF export per conversation item | [F07_pdf_export.md](F07_pdf_export.md) | Large |
| 8 | Business Glossary | [F08_business_glossary.md](F08_business_glossary.md) | Medium |
| 9 | Searchable text viewer component | [F09_searchable_text_viewer.md](F09_searchable_text_viewer.md) | Medium |
| 10 | View/Edit tabs for Data Dictionary | [F10_data_dictionary_tabs.md](F10_data_dictionary_tabs.md) | Small |
| 11 | `MODEL_SELECTION_POSSIBLE` feature flag | [F11_model_selection_flag.md](F11_model_selection_flag.md) | Small |
| 12 | ZIP file upload support | [F12_zip_upload.md](F12_zip_upload.md) | Small |
| 13 | Automatic CSV backup on upload | [F13_csv_backup_on_upload.md](F13_csv_backup_on_upload.md) | Small |
| 14 | `format_result_for_prompt()` with truncation | [F14_result_truncation.md](F14_result_truncation.md) | Small |
| 15 | Shared UI utilities module | [F15_ui_utils_module.md](F15_ui_utils_module.md) | Small |
| 16 | Material icons and visual polish | [F16_material_icons.md](F16_material_icons.md) | Small |
| 17 | `.streamlit/config.toml` upload size | [F17_streamlit_config.md](F17_streamlit_config.md) | Trivial |
| 18 | "Clear history" button in prompt history | [F18_clear_prompt_history.md](F18_clear_prompt_history.md) | Trivial |
| 19 | Direct `st.chat_input` prefill | [F19_chat_input_prefill.md](F19_chat_input_prefill.md) | Small |

---

## Implementation Notes

- Features are **independent** unless noted in the individual files.
- Some features have **dependencies** on other features — these are called out at the top of each file.
- Recommended implementation order: start with independent small/trivial features, then work up to large ones.
- A suggested order that respects dependencies: F17 → F18 → F11 → F13 → F12 → F14 → F16 → F19 → F15 → F02 → F04 → F01 → F10 → F09 → F03 → F08 → F06 → F07 → F05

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
