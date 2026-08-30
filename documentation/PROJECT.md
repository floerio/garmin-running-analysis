# Garmin Running Analysis — Project Documentation

## Overview
A personal AI-powered data assistant for Garmin running data, built by Oliver Floericke. Ask questions in plain English — the app generates DuckDB SQL, queries the data, renders a chart if useful, and formulates a plain-English answer.

- **App title:** Garmin Running Analysis

- **Live demo:** https://ofl-running.duckdns.org *(password protected)*
- **GitLab repo:** `git@iteragit.iteratec.de:ofl/garmin-running-analysis.git`

---

## File Structure

```
garmin-running-analysis/
├── .env                          # API credentials and config (not committed)
├── .venv                         # Python virtual environment
├── requirements.txt              # Python dependencies
├── data.csv                      # Source data (Garmin running activities export)
├── data.parquet                  # Auto-generated from data.csv (faster queries)
├── app.py                        # Thin orchestrator: auth, startup cache, st.navigation()
├── pages/
│   ├── chat.py                   # Main chat UI (all conversation logic)
│   ├── config.py                 # Configuration page (model, data upload/download, prompts, queries)
│   ├── log.py                    # Log viewer page (level filter, refresh, clear)
│   ├── login.py                  # Login page (served when unauthenticated, nav bar hidden)
│   └── sql_browser.py            # SQL Browser page (editor, sample queries, schema sidebar, CSV download)
├── src/
│   ├── __init__.py
│   ├── core.py                   # Shared logic: DuckDB, LLM calls, chart rendering
│   ├── prompt_manager.py         # Prompt loading, saving, rendering, and reverting
│   ├── query_manager.py          # Pre-defined query loading, saving, reverting, and metadata
│   ├── data_dictionary_manager.py# Data dictionary load/save/revert (plain Markdown)
│   ├── business_glossary_manager.py # Business glossary load/save/revert (plain Markdown)
│   ├── ui_utils.py               # Shared UI helpers: password gate, prompt history, PDF export
│   └── query_assistant.py        # CLI entry point
├── prompts/                      # AI prompt files (Markdown, {placeholder} syntax)
│   ├── sql_guidelines.md         # Shared block: DuckDB SQL rules
│   ├── generate_sql.md           # SQL generation
│   ├── fix_sql.md                # SQL fixing on error
│   ├── generate_chart_code.md    # Chart code generation
│   ├── formulate_answer.md       # Structured answer formulation
│   ├── suggest_followups.md      # Follow-up question suggestions
│   ├── chat_intent.md            # Chat mode: intent classification
│   ├── chat_followup.md          # Chat mode: follow-up answer
│   ├── chat_general.md           # Chat mode: general conversational answer
│   └── user/                     # User overrides (gitignored, originals never modified)
├── queries/
│   ├── default_queries/
│   │   ├── query_1.md            # Pre-defined query 1
│   │   ├── query_2.md            # Pre-defined query 2
│   │   ├── query_3.md            # Pre-defined query 3
│   │   ├── query_4.md            # Pre-defined query 4
│   │   └── query_5.md            # Pre-defined query 5
│   └── user/                     # User overrides (gitignored)
├── data_dictionary/
│   └── default.md                # Column names, types, descriptions (Markdown)
├── business_glossary/
│   └── default.md                # Running terms, Garmin metric names, user phrasings
├── .streamlit/
│   └── config.toml               # maxUploadSize = 2048
├── Dockerfile
├── docker-compose.yml
├── .dockerignore
├── deploy.sh                     # One-command deploy: build → push GHCR → pull & restart on VPS
├── documentation/
│   ├── DEPLOYMENT.md             # Deployment guide
│   ├── PROJECT.md                # This file
│   └── feature_list/             # Feature backlog with per-feature implementation files
└── .pi/skills/                   # AI coding agent skills
```

---

## Data
- **Source:** Garmin Connect activity export (CSV) or direct API sync
- **File:** `data.csv` → auto-converted to `data.parquet` on startup
- **Content:** Running activities with automatic Garmin Connect sync. Key columns:
  - `Activity Type`, `Date`, `Title`, `Distance`, `Calories`, `Time`
  - `Avg HR`, `Max HR`, `Avg Pace`, `Best Pace`
  - `Total Ascent`, `Total Descent`, `Avg Run Cadence`, `Max Run Cadence`
  - `Avg Stride Length`, `Avg Vertical Ratio`, `Avg Vertical Oscillation`
  - `Avg Ground Contact Time`, `Avg GAP`, `Normalized Power® (NP®)`
  - `Training Stress Score®`, `Avg Power`, `Max Power`, `Steps`
  - `Body Battery Drain`, `Decompression`, `Best Lap Time`, `Number of Laps`
  - `Moving Time`, `Elapsed Time`, `Min Elevation`, `Max Elevation`
- **Locations in data:** Hamburg (majority), Gremersdorf, Kungälv
- **Date range:** October 2023 – August 2026
- **Total runs:** 358

### CSV Quirks
- Decimal separator is `,` (e.g. `"8,76"` for distance) — handled via `TRY_CAST(REPLACE(Distance, ',', '.') AS DOUBLE)` in SQL
- `Body Battery Drain` contains values like `'-15` — handled via `sample_size=-1, ignore_errors=true` in `read_csv_auto()`

---

## Configuration

### `.env`
```
OPENAI_API_KEY=<your-key>
OPENAI_BASE_URL=https://api.mistral.ai/v1
OPENAI_MODEL=mistral-medium-latest
APP_PASSWORD=<your-password>           # If set, enables a simple password gate
# MODEL_SELECTION_POSSIBLE=true        # If set to true, shows model selector on Config page
```

`OPENAI_BASE_URL` must point to an OpenAI-compatible API. The app uses the Mistral API directly.
Any OpenAI-compatible provider works — just change `OPENAI_BASE_URL` and `OPENAI_MODEL` accordingly.

### Script constants (`src/core.py`)
```python
CSV_FILE = "data.csv"
PARQUET_FILE = "data.parquet"
MODEL = os.getenv("OPENAI_MODEL", "gpt-4o")            # fallback if env not set
MODEL_SELECTION_POSSIBLE = os.getenv("MODEL_SELECTION_POSSIBLE", "").strip().lower() == "true"
LLM_RESULT_ROW_LIMIT = 200                             # max rows passed to the LLM in prompts
```

---

## Setup

```bash
cd garmin-running-analysis
python3 -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### `requirements.txt`
```
openai
duckdb
pandas
python-dotenv
matplotlib
streamlit
reportlab
```

---

## Usage

### Streamlit web UI
```bash
cd garmin-running-analysis
source .venv/bin/activate
streamlit run app.py
```
Opens in the browser at `http://localhost:8501`. Supports:
- Chat-style interface with full conversation history
- Structured answer (Facts / Summary / Analysis / Suggestions) per question
- SQL display, data table, and chart per question
- Per-answer PDF export (question + answer + chart + SQL)
- Pre-defined query buttons in the sidebar
- Follow-up question suggestions (AI-generated pills below each answer)
- Chat Mode toggle (intent classification for conversational follow-ups)
- Optional password gate via `APP_PASSWORD` env var
- Clear conversation button

### Pages

| Page | File | Description |
|------|------|-------------|
| **Chat** | `pages/chat.py` | Main chat interface |
| **Config** | `pages/config.py` | Model selector (when enabled), data upload/download, prompt editor, query editor, data dictionary editor, business glossary editor, chart toggle, chat mode toggle, follow-up suggestions toggle |
| **SQL Browser** | `pages/sql_browser.py` | Write and run DuckDB SQL directly; schema sidebar; sample queries; CSV download |
| **Log** | `pages/log.py` | View `app.log` with level filtering, refresh, and clear |
| **Login** | `pages/login.py` | Password entry; only served when `APP_PASSWORD` is set and user is unauthenticated |

### Model Selector
The model selector on the Config page is controlled by the `MODEL_SELECTION_POSSIBLE` environment variable:
- `MODEL_SELECTION_POSSIBLE=true` — dropdown visible; user can switch models at runtime (developer/admin mode).
- Unset or any other value — model is fixed by `OPENAI_MODEL`; no model UI shown (end-user mode).

### Pre-defined Queries
5 pre-defined queries selectable from the sidebar. Clicking one pre-fills the chat input. Editable on the Config page; user overrides saved to `queries/user/` (gitignored); originals never modified.

### CLI — Interactive mode
```bash
python -m src.query_assistant
```
Type questions at the prompt. Exit with `/exit`, `exit`, or `quit`.

### CLI — Single question mode
```bash
python -m src.query_assistant "how many runs have i done"
python -m src.query_assistant "show my total distance per month"
```

---

## Pipeline (Step by Step)

```
User Question
     │
     ▼
1. ensure_parquet()             → converts data.csv → data.parquet if CSV is newer
     │
     ▼
2. get_schema()                 → reads column names/types + 5 sample rows from Parquet
     │
     ▼
[Chat Mode ON?]
     │ YES → classify_intent()  → LLM classifies: "data_question" | "followup" | "general"
     │         ├─ followup      → formulate_followup_answer() — answers from last result
     │         ├─ general       → formulate_general_answer()  — conversational reply
     │         └─ data_question → continues pipeline below
     │ NO  → continues pipeline below
     │
     ▼
3. generate_sql()               → LLM generates DuckDB SQL (temperature=0)
     │
     ▼
4. run_query_with_retries()     → DuckDB executes SQL on data.parquet → DataFrame
     │  (on error)                calls fix_sql() → LLM fixes broken SQL, retries up to 3×
     │
     ▼
5. format_result_for_prompt()   → truncates DataFrame to 200 rows for LLM injection;
     │                             appends a note when result is larger
     ▼
6. formulate_answer()           → LLM writes structured answer (temperature=0)
     │                             sections: Facts / Summary / Analysis / Suggestions
     ▼
7. generate_chart_code()        → LLM decides if chart is useful, returns matplotlib code
     │                             (or None if not worth visualising)
     ▼
   render_chart()               → patches code, execs with df in scope, returns Figure
     │
     ▼
8. generate_followup_suggestions() → LLM suggests 3 follow-up questions (shown as pills)
```

All LLM calls pass the currently selected model (`st.session_state.selected_model`).

---

## Data Management

Managed via the Config page.

### Upload
- **Accepts `.csv` and `.zip`**: ZIP must contain exactly one CSV; multiple CSVs or invalid ZIPs are rejected with a clear error
- **Merge mode**: New activities merged, duplicates skipped
- **Duplicate detection**: `Date + Title + Activity Type` as unique key
- **Column validation**: Ensures uploaded CSV matches existing structure
- **Date normalization**: Handles different date formats
- **Whitespace handling**: Strips extra spaces from string columns

### Download
- Exports current `data.csv` as a browser download

---

## Prompt System

All LLM prompts are externalized into Markdown files for runtime editing.

### Architecture
- **Prompt files**: `prompts/*.md` with `{placeholder}` syntax
- **Shared blocks**: `sql_guidelines.md` injected into SQL prompts
- **User overrides**: Saved to `prompts/user/` (gitignored); originals never modified
- **Prompt manager**: `src/prompt_manager.py` — load, render, save, revert

### Available Prompts

| Prompt | Purpose | Key Placeholders |
|--------|---------|------------------|
| `sql_guidelines` | DuckDB SQL rules (shared block) | — |
| `generate_sql` | SQL query generation | `{question}`, `{schema}`, `{schema_description}`, `{sql_guidelines}`, `{business_glossary}`, `{history_section}` |
| `fix_sql` | SQL error fixing | `{sql}`, `{error}`, `{schema}`, `{schema_description}`, `{sql_guidelines}` |
| `generate_chart_code` | Chart code generation | `{question}`, `{result_str}`, `{schema_description}` |
| `formulate_answer` | Structured answer formulation | `{question}`, `{result_str}`, `{schema_description}`, `{business_glossary}`, `{history_section}` |
| `suggest_followups` | Follow-up question suggestions | `{question}`, `{result_str}` |
| `chat_intent` | Chat mode: classify question intent | `{question}`, `{last_question}`, `{last_result_preview}`, `{history_section}` |
| `chat_followup` | Chat mode: answer follow-up from last result | `{question}`, `{last_question}`, `{last_result}`, `{history_section}` |
| `chat_general` | Chat mode: conversational reply | `{question}`, `{history_section}` |

---

## Design Decisions

| Decision | Reason |
|----------|--------|
| **DuckDB** | Reads Parquet/CSV directly, no DB setup, fast on large files |
| **Parquet over CSV** | Binary columnar format: 3–10× faster queries, typed schema |
| **Auto CSV→Parquet conversion** | Compares file mtimes — regenerates only when `data.csv` is newer |
| **Schema passed to LLM** | Column names, types, and sample rows improve SQL generation |
| **`src/core.py` shared module** | All LLM/DuckDB/chart logic; both CLI and web UI import it — no duplication |
| **`src/prompt_manager.py`** | Load/save/revert/render with `PROMPT_META` (title + placeholder reference per prompt) |
| **`src/query_manager.py`** | Load/save/revert with `QUERY_META` (title + description per query) |
| **`src/data_dictionary_manager.py`** | `data_dictionary/default.md` as plain Markdown; load/save/revert/is_modified |
| **`src/business_glossary_manager.py`** | `business_glossary/default.md` — running-specific terms; injected into `generate_sql` and `formulate_answer` as `{business_glossary}` |
| **`src/ui_utils.py`** | Shared UI helpers used by `app.py` and `pages/config.py`: prompt history, password gate, PDF export |
| **PDF export** | Per-answer `📄 Export as PDF` button; ReportLab renders question, answer (Markdown → flowables), chart image, and SQL into A4 |
| **Chat Mode** | `classify_intent()` routes each question: "data_question" runs the full pipeline; "followup" and "general" skip SQL entirely — faster and cheaper |
| **Follow-up suggestions** | `generate_followup_suggestions()` runs after each data answer; 3 AI-suggested questions rendered as clickable pills below the answer |
| **`MODEL_SELECTION_POSSIBLE` flag** | Controls whether the model dropdown is shown on the Config page; when off, model is fixed by `OPENAI_MODEL` |
| **Two LLM calls (SQL + answer)** | Clean separation of concerns |
| **`temperature=0` everywhere** | Fully deterministic output across all LLM calls |
| **SQL retry loop (3 attempts)** | LLM receives broken SQL + error message and fixes it automatically |
| **LLM result truncation** | `format_result_for_prompt()` caps results at 200 rows before injection; appended note prevents LLM from overstating completeness |
| **Structured answer format** | `formulate_answer.md` instructs four sections (Facts / Summary / Analysis / Suggestions); renders natively as Markdown |
| **Prompt placeholder reference table** | Config page shows per-prompt placeholder table; `PROMPT_META` in `prompt_manager.py` is the single source of truth |
| **Chart via `exec()`** | LLM generates matplotlib code executed in-process with `df`, `plt`, `pd`, `np`, `FuncFormatter`, `safe_pace_to_seconds` in scope |
| **Chart code patching** | Generated code patched before exec to fix known LLM mistakes (e.g. `set_formatter` → `set_major_formatter`) |
| **Datetime → string conversion** | `datetime64` columns converted to strings before charting so `.str` accessor calls don't fail |
| **Matplotlib `Agg` backend** | Set in `app.py` before any pyplot import; headless rendering, figures via `st.pyplot()` |
| **Emoji stripping** | String columns stripped of non-ASCII before charting to avoid matplotlib font warnings |
| **Question as suptitle** | User question injected as bold chart title so context is always visible |
| **Material icons** | All UI icons use Streamlit's `:material/icon_name:` syntax (Google Material Symbols) throughout `app.py`, `pages/config.py`, `pages/sql_browser.py`, `pages/log.py` — no emoji icons in the UI |
| **Password gate** | Optional `APP_PASSWORD` env var enables a login screen; skipped when unset (local dev) |
| **File logging** | Warnings and errors written to `app.log` with timestamps |
| **`data.csv` baked into image** | No volume mount needed; deploy script handles updates via a new image build |

---

## Known Issues / Future Work
- [ ] All features from the backlog are now implemented.

See `documentation/PROJECT.md` for full project documentation.
