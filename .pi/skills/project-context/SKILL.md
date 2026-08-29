---
name: project-context
description: "[REQUIRED] Always load at the start of every session for this project. Provides full context about the garmin-running-analysis project: what it is, its architecture, tech stack, file layout, data schema, deployment setup, and coding conventions. Load this before doing any work in this repository."
---

# Garmin Running Analysis — Project Context

## What This Project Is

A personal AI-powered data assistant for Garmin running data, built by Oliver Floericke. Users ask natural language questions; the app generates DuckDB SQL, queries the data, formulates a plain-English answer, and renders a matplotlib chart automatically.

- **App title:** Garmin Running Analysis

- **Live demo:** https://ofl-running.duckdns.org *(password protected)*
- **GitLab repo:** `git@iteragit.iteratec.de:ofl/garmin-running-analysis.git`

---

## Tech Stack

| Layer | Technology |
|---|---|
| UI | Streamlit (`app.py` orchestrator + `pages/chat.py`, `pages/config.py`, `pages/log.py`, `pages/sql_browser.py`, `pages/login.py`) |
| Query engine | DuckDB (queries `data.parquet`) |
| LLM | OpenAI-compatible API (default: Mistral via `https://api.mistral.ai/v1`) |
| Charts | matplotlib (`exec()`-based, headless `Agg` backend) |
| Data | Garmin Connect CSV export → auto-converted to Parquet |
| Deployment | Docker → GHCR → Hetzner VPS via Traefik reverse proxy |

---

## Project File Layout

```
ofl-running-analysis/
├── app.py                    # Thin orchestrator: auth check, startup cache, st.navigation()
├── pages/
│   ├── chat.py               # Main chat UI (all conversation logic)
│   ├── config.py             # Config page: model selector, data upload/download, prompt & query editor
│   ├── log.py                # Log viewer page (level filter, refresh, clear)
│   ├── login.py              # Login page (served when APP_PASSWORD is set and user is unauthenticated)
│   └── sql_browser.py        # SQL Browser page (editor, sample queries, schema sidebar, CSV download)
├── src/
│   ├── core.py               # ALL shared logic: DuckDB, LLM calls, chart rendering
│   ├── prompt_manager.py     # Prompt loading, saving, rendering, reverting
│   ├── query_manager.py      # Pre-defined query loading/saving/reverting + QUERY_META
│   ├── data_dictionary_manager.py  # data_dictionary/default.md load/save/revert
│   ├── business_glossary_manager.py# business_glossary/default.md load/save/revert
│   ├── ui_utils.py           # Shared UI helpers: password gate, prompt history, PDF export
│   └── query_assistant.py    # CLI entry point
├── prompts/                  # LLM prompt files (Markdown, {placeholder} syntax)
│   ├── sql_guidelines.md     # Shared DuckDB SQL rules block
│   ├── generate_sql.md       # SQL generation
│   ├── fix_sql.md            # SQL fixing on error
│   ├── generate_chart_code.md# Chart code generation
│   ├── formulate_answer.md   # Structured answer formulation
│   ├── suggest_followups.md  # Follow-up question suggestions
│   ├── chat_intent.md        # Chat mode: intent classification
│   ├── chat_followup.md      # Chat mode: follow-up answer from last result
│   ├── chat_general.md       # Chat mode: general conversational answer
│   └── user/                 # User overrides (gitignored, never modify originals)
├── queries/
│   ├── default_queries/      # query_1.md … query_5.md (pre-defined sidebar queries)
│   └── user/                 # User overrides (gitignored)
├── data_dictionary/
│   └── default.md            # Column names, types, descriptions (plain Markdown)
├── business_glossary/
│   └── default.md            # Running-specific terms and Garmin metric names
├── .streamlit/
│   └── config.toml           # maxUploadSize = 2048
├── data.csv                  # Garmin running export (source of truth, baked into Docker image)
├── data.parquet              # Auto-generated from data.csv on startup
├── documentation/
│   ├── PROJECT.md            # Full project documentation
│   ├── DEPLOYMENT.md         # Full deployment guide
│   └── feature_list/         # Feature backlog with per-feature implementation files
├── Dockerfile
├── docker-compose.yml
├── deploy.sh                 # One-command deploy: build → push GHCR → pull & restart on VPS
├── requirements.txt          # openai, duckdb, pandas, python-dotenv, matplotlib, streamlit, reportlab
└── .pi/skills/               # AI coding agent skills
```

---

## Pipeline (How a Question Is Answered)

```
User Question
  → ensure_parquet()               CSV→Parquet if data.csv is newer
  → get_schema()                   Column names/types + 5 sample rows → context for LLM
  [Chat Mode ON?]
    → classify_intent()            LLM classifies: data_question / followup / general
      ├─ followup → formulate_followup_answer()   answers from last result, skip SQL
      ├─ general  → formulate_general_answer()    conversational reply, skip SQL
      └─ data_question → continues below
  → generate_sql()                 LLM writes DuckDB SQL (temperature=0)
  → run_query_with_retries()       DuckDB executes SQL; on error calls fix_sql() up to 3×
  → format_result_for_prompt()     truncates to 200 rows for LLM injection
  → formulate_answer()             LLM writes structured answer (Facts/Summary/Analysis/Suggestions)
  → generate_chart_code()          LLM returns matplotlib code or None
  → render_chart()                 exec() with df, plt, pd, np, FuncFormatter, safe_pace_to_seconds in scope
  → generate_followup_suggestions() LLM suggests 3 follow-up questions (shown as pills)
```

All LLM calls use `st.session_state.selected_model` (controlled by `MODEL_SELECTION_POSSIBLE` flag).

---

## Data

- **Source:** Garmin Connect activity CSV export
- **Rows:** 358 running activities, Oct 2023 – Aug 2026
- **Locations:** Hamburg (majority), Gremersdorf, Kungälv

### Key Columns (from `data_dictionary/default.md`)

| Column | Type | Notes |
|---|---|---|
| Activity Type | string | Running, Cycling, Walking, Other |
| Date | datetime | YYYY-MM-DD HH:MM:SS |
| Title | string | Activity name |
| Distance | float | km; CSV uses `,` decimal → `REPLACE(Distance, ',', '.')` in SQL |
| Time / Moving Time / Elapsed Time | duration | HH:MM:SS |
| Avg HR / Max HR | int | bpm |
| Avg Pace / Best Pace | duration | MM:SS per km |
| Avg Run Cadence / Max Run Cadence | int | steps/min |
| Total Ascent / Total Descent | int | meters |
| Avg Stride Length | float | meters |
| Avg Power / Max Power / Normalized Power | int | watts |
| Training Stress Score | float | TSS |
| Body Battery Drain | int | negative = drain; raw value may be prefixed with `'` |
| Steps | int | total steps |
| Calories | int | kcal |
| Number of Laps | int | |
| Min/Max Elevation | int | meters |

**CSV quirks:**
- Decimal separator is `,` → use `TRY_CAST(REPLACE("Distance", ',', '.') AS DOUBLE)`
- `Body Battery Drain` contains values like `'-15` → loaded with `ignore_errors=true`

---

## Configuration (`.env`)

```
OPENAI_API_KEY=<key>
OPENAI_BASE_URL=https://api.mistral.ai/v1
OPENAI_MODEL=mistral-medium-latest
APP_PASSWORD=<password>          # enables password gate in web UI
DOMAIN=ofl-running.duckdns.org   # server .env only
```

Script constants in `src/core.py`:
```python
CSV_FILE = "data.csv"
PARQUET_FILE = "data.parquet"
MODEL = os.getenv("OPENAI_MODEL", "gpt-4o")
MODEL_SELECTION_POSSIBLE = os.getenv("MODEL_SELECTION_POSSIBLE", "").strip().lower() == "true"
LLM_RESULT_ROW_LIMIT = 200
```

---

## Deployment

| Item | Value |
|---|---|
| Server | Hetzner VPS, SSH alias `ht2-cmd` (`46.224.167.17`), user `peter` |
| App dir on server | `~/apps/ofl-running-analysis` |
| Container image | see `docker-compose.yml` and `deploy.sh` for current image name |
| Reverse proxy | Traefik at `~/traefik/` on `ht2-cmd`, external `proxy` Docker network |
| TLS | Let's Encrypt via Traefik HTTP-01 challenge |
| Docker Compose | v2 plugin (`docker compose`, no hyphen) |

**Deploy command (from local Mac):**
```bash
./deploy.sh   # build (linux/amd64) → push GHCR → SSH pull & restart
```

**Day-to-day server ops:**
```bash
ssh ht2-cmd
cd ~/apps/ofl-running-analysis
docker compose logs -f
docker compose restart
docker compose ps
```

**`data.csv` is baked into the Docker image** — updating it requires a new `./deploy.sh`.

---

## Coding Conventions

- **Python 3.14** (local: `python3.14`, Docker: `python:3.14-slim`)
- All shared logic lives in `src/core.py` — both CLI and web UI import it, no duplication
- All LLM prompts are in `prompts/` as Markdown with `{placeholder}` syntax; **never hardcode prompts in Python**
- User prompt/query overrides go to `prompts/user/` and `queries/user/` (gitignored) — **never modify originals**
- `temperature=0` for all LLM calls (deterministic output)
- Chart code is executed via `exec()` with `df`, `plt`, `pd`, `np`, `FuncFormatter`, `safe_pace_to_seconds` in scope
- Matplotlib backend is `Agg` (headless) — set before any pyplot import in `app.py`
- Charts use `suptitle` with the user question as bold title
- File logging to `app.log` with timestamps
- Duplicate detection for CSV uploads: `Date + Title + Activity Type` as unique key

---

## Key Design Decisions

- **DuckDB** — reads Parquet/CSV directly, no DB setup needed
- **Parquet** — 3–10× faster queries than CSV, auto-regenerated when `data.csv` is newer
- **Schema passed to LLM** — column names, types, and 5 sample rows improve SQL generation
- **SQL retry loop** — LLM receives broken SQL + error and self-corrects, up to 3 attempts
- **Model selector** — fetches live from provider API, filters out non-chat models; visibility controlled by `MODEL_SELECTION_POSSIBLE` env flag
- **Chat Mode** — `classify_intent()` routes each question; followup/general skip SQL entirely
- **Follow-up suggestions** — `generate_followup_suggestions()` returns 3 AI-suggested questions as clickable pills after each data answer
- **PDF export** — `build_pdf_export()` in `src/ui_utils.py`; per-answer download button in `app.py`
- **Business Glossary** — `business_glossary/default.md` injected into `generate_sql` and `formulate_answer` as `{business_glossary}`
- **SQL Browser** — `pages/sql_browser.py` with editor, sample queries, schema sidebar, CSV download
- **Log Viewer** — `pages/log.py` with level filtering, refresh, and clear
- **Chart via `exec()`** — generated code patched before exec to fix known LLM mistakes (e.g. `set_formatter` → `set_major_formatter`)
- **Password gate** — optional `APP_PASSWORD` prevents unauthenticated API cost abuse
- **`data.csv` baked into image** — no volume mount needed; deploy script handles updates

---

## Standing Rules

- **Whenever `documentation/PROJECT.md` is updated, `README.md` must also be updated** to stay in sync. Both files are the public-facing and internal-facing views of the same project state — they must never diverge.

---

## Key Documents (load for deeper detail)

- Full project docs: `documentation/PROJECT.md`
- Deployment guide: `documentation/DEPLOYMENT.md`
- Data dictionary: `data_dictionary/default.md`
- Business glossary: `business_glossary/default.md`
- Prompt files: `prompts/*.md`
- Deprecated/historical docs: `documentation/_deprecated/` (ignore when updating docs)
