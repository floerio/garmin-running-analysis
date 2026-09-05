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
| UI | Streamlit (`app.py` orchestrator + `pages/chat.py`, `pages/config.py`, `pages/log.py`, `pages/sql_browser.py`, `pages/login.py`, `pages/run_explorer.py`) |
| Query engine | DuckDB (queries `data.parquet` and `splits.parquet`) |
| LLM | OpenAI-compatible API (default: Mistral via `https://api.mistral.ai/v1`) |
| Charts | matplotlib (`exec()`-based, headless `Agg` backend) |
| Data | Garmin Connect CSV export → auto-converted to Parquet; **Split data in separate files** |
| Deployment | Docker → GitLab Container Registry → Hetzner VPS via Traefik reverse proxy |

---

## Project File Layout

```
ofl-running-analysis/
├── app.py                    # Thin orchestrator: auth check, startup cache, st.navigation()
├── pages/
│   ├── chat.py               # Main chat UI (all conversation logic)
│   ├── config.py             # Config page: model selector, data upload/download, prompt & query editor, **Garmin sync**
│   ├── log.py                # Log viewer page (level filter, refresh, clear)
│   ├── login.py              # Login page (served when APP_PASSWORD is set and user is unauthenticated)
│   ├── sql_browser.py        # SQL Browser page (editor, sample queries, schema sidebar, CSV download)
│   ├── run_explorer.py       # Run Explorer: browse activities, click to view splits, maps, and elevation profiles (no LLM)
│   └── track_management.py   # Track Management: organize runs into routes, view/edit/delete tracks (no LLM)
├── src/
│   ├── core.py               # ALL shared logic: DuckDB, LLM calls, chart rendering, **schema includes splits table**
│   ├── prompt_manager.py     # Prompt loading, saving, rendering, reverting
│   ├── query_manager.py      # Pre-defined query loading/saving/reverting + QUERY_META
│   ├── data_dictionary_manager.py  # data_dictionary/default.md load/save/revert
│   ├── business_glossary_manager.py# business_glossary/default.md load/save/revert
│   ├── ui_utils.py           # Shared UI helpers: password gate, prompt history, PDF export
│   ├── query_assistant.py    # CLI entry point
│   └── garmin_client.py      # **Garmin Connect API integration (sync activities + splits, numeric value conversion)**
├── prompts/                  # LLM prompt files (Markdown, {placeholder} syntax)
│   ├── sql_guidelines.md     # Shared DuckDB SQL rules block
│   ├── generate_sql.md       # SQL generation
│   ├── fix_sql.md            # SQL fixing on error
│   ├── generate_chart_code.md# Chart code generation
│   ├── fix_chart_code.md     # **Chart code fixing on error**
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
│   └── default.md            # Column names, types, descriptions (plain Markdown) - **includes split data**
├── business_glossary/
│   └── default.md            # Running-specific terms and Garmin metric names - **includes split terms**
├── .streamlit/
│   └── config.toml           # maxUploadSize = 2048
├── data_files/               # **Data subfolder for cleaner project structure**
│   ├── data.csv              # Garmin running export (source of truth, baked into Docker image)
│   ├── data.parquet          # Auto-generated from data.csv on startup
│   ├── splits.csv            # **Split/lap data for each activity**
│   └── splits.parquet        # **Auto-generated from splits.csv**
├── documentation/
│   ├── PROJECT.md            # Full project documentation
│   ├── DEPLOYMENT.md         # Full deployment guide
│   └── feature_list/         # Feature backlog with per-feature implementation files
├── deployment_docker/
│   ├── Dockerfile
│   ├── docker-compose.yml       # Volume mounts for garmin_tokens/ and logs/
│   └── deploy.sh                 # One-command deploy: build → push GitLab Registry → pull & restart on VPS
├── get_garmin_tokens.py         # Get Garmin OAuth tokens and deploy to VPS with --copy-to-vps flag
├── requirements.txt          # openai, duckdb, pandas, python-dotenv, matplotlib, streamlit, reportlab
└── .pi/skills/               # AI coding agent skills
```

---

## Pipeline (How a Question Is Answered)

```
User Question
  → ensure_parquet()               CSV→Parquet if data.csv is newer; **also converts splits.csv→splits.parquet**
  → get_schema()                   Column names/types + 5 sample rows → context for LLM; **automatically includes splits table**
  [Chat Mode ON?]
    → classify_intent()            LLM classifies: data_question / followup / general
      ├─ followup → formulate_followup_answer()   answers from last result, skip SQL
      ├─ general  → formulate_general_answer()    conversational reply, skip SQL
      └─ data_question → continues below
  → generate_sql()                 LLM writes DuckDB SQL (temperature=0); **can query both data and splits tables**
  → run_query_with_retries()       DuckDB executes SQL; on error calls fix_sql() up to 3×
  → format_result_for_prompt()     truncates to 200 rows for LLM injection
  → formulate_answer()             LLM writes structured answer (Facts/Summary/Analysis/Suggestions)
  → generate_chart_code()          LLM returns matplotlib code or None
  → render_chart_with_retries()   exec() with df, plt, pd, np, FuncFormatter, safe_pace_to_seconds in scope; **retries up to 3× with LLM fixing on error**
  → generate_followup_suggestions() LLM suggests 3 follow-up questions (shown as pills)
```

All LLM calls use `st.session_state.selected_model` (controlled by `MODEL_SELECTION_POSSIBLE` flag).

---

## Data

- **Source:** Garmin Connect activity CSV export or **direct API sync with splits**
- **Rows:** 1312+ running activities, Oct 2023 – Sep 2026
- **Splits:** 24,000+ split/lap records across all activities
- **Locations:** Hamburg (majority), Gremersdorf, Kungälv
- **File Organization:** All data files in `data_files/` subfolder

### Key Columns (from `data_dictionary/default.md`)

**Activities Table (`data.csv` / `data.parquet`):**

| Column | Type | Notes |
|---|---|---|
| activity_id | string | **Foreign key to splits table** |
| Activity Type | string | Running, Cycling, Walking, Other |
| Date | datetime | YYYY-MM-DD HH:MM:SS |
| Title | string | Activity name |
| Distance | float | **meters in raw data, present as km in answers**; CSV uses `,` decimal → `REPLACE(Distance, ',', '.')` in SQL |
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

**Splits Table (`splits.csv` / `splits.parquet`):**

| Column | Type | Notes |
|---|---|---|
| activity_id | string | **Links to activities table** |
| split_number | int | Sequential split number (1, 2, 3, ...) |
| split_distance_m | float | **meters in raw data, present as km in answers** |
| split_time_s | float | Duration in seconds |
| avg_hr / max_hr | int | bpm |
| start_time | string | Split start timestamp |
| avg_pace | float | Speed in m/s (convert to MM:SS/km) |
| avg_cadence / max_cadence | float | steps/min |
| avg_stride_length | float | meters |
| elevation_gain_m / elevation_loss_m | float | meters |
| calories | int | kcal |
| lap_index | int | Garmin lap number |
| intensity_type | string | INTERVAL, ACTIVE, WARMUP, COOLDOWN |
| message_index | int | Garmin message index |

**CSV quirks:**
- Decimal separator is `,` → use `TRY_CAST(REPLACE("Distance", ',', '.') AS DOUBLE)`
- `Body Battery Drain` contains values like `'-15` → loaded with `ignore_errors=true`
- **Split distances in meters** → LLM converts to km in answers (divide by 1000)

---

## Configuration (`.env`)

```
OPENAI_API_KEY=<key>
OPENAI_BASE_URL=https://api.mistral.ai/v1
OPENAI_MODEL=mistral-medium-latest
APP_PASSWORD=<password>          # enables password gate in web UI
DOMAIN=ofl-running.duckdns.org   # server .env only
GARMIN_EMAIL=<email>            # Required for Garmin Connect sync
GARMIN_PASSWORD=<password>      # Required for Garmin Connect sync
```

Script constants in `src/core.py`:
```python
DATA_DIR = "data_files"
CSV_FILE = f"{DATA_DIR}/data.csv"
PARQUET_FILE = f"{DATA_DIR}/data.parquet"
SPLITS_CSV_FILE = f"{DATA_DIR}/splits.csv"
SPLITS_PARQUET_FILE = f"{DATA_DIR}/splits.parquet"
MODEL = os.getenv("OPENAI_MODEL", "gpt-4o")
MODEL_SELECTION_POSSIBLE = os.getenv("MODEL_SELECTION_POSSIBLE", "").strip().lower() == "true"
LLM_RESULT_ROW_LIMIT = 200
```

Garmin Connect Sync constants in `src/garmin_client.py`:
```python
DEFAULT_LIMIT = 10000      # Max activities to fetch
BATCH_SIZE = 100          # Activities per API call
```

---

## Deployment

| Item | Value |
|---|---|
| Server | Hetzner VPS, SSH alias `ht2` (`46.224.167.17`), user `peter` |
| App dir on server | `~/apps/ofl-running-analysis` |
| Container image | see `deployment_docker/docker-compose.yml` and `deployment_docker/deploy.sh` for current image name |
| Reverse proxy | Traefik at `~/traefik/` on `ht2-cmd`, external `proxy` Docker network |
| TLS | Let's Encrypt via Traefik HTTP-01 challenge |
| Docker Compose | v2 plugin (`docker compose`, no hyphen) |
| Token Storage | `~/apps/ofl-running-analysis/garmin_tokens/` on VPS, mounted to `/root/.garminconnect/` in container |
| Log Storage | `~/apps/ofl-running-analysis/logs/app.log` on VPS, mounted to `/app/logs/app.log` in container |

**Deploy command (from local Mac):**
```bash
./deployment_docker/deploy.sh   # build (linux/amd64) → push GitLab Registry → SSH pull & restart
```

**Token refresh command (when Garmin auth fails):**
```bash
cd /Users/oliver/Projects/garmin-running-analysis
.venv/bin/python get_garmin_tokens.py --copy-to-vps ht2
```

**Day-to-day server ops:**
```bash
ssh ht2
cd ~/apps/ofl-running-analysis
docker compose logs -f
docker compose restart
docker compose ps
```

**View application logs:**
```bash
cat ~/apps/ofl-running-analysis/logs/app.log
tail -f ~/apps/ofl-running-analysis/logs/app.log
```

**`data.csv` is baked into the Docker image** — updating it requires a new `./deployment_docker/deploy.sh`.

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

- **DuckDB** — reads Parquet/CSV directly, no DB setup needed; **queries both data and splits tables**
- **Parquet** — 3–10× faster queries than CSV, auto-regenerated when CSV is newer
- **Schema passed to LLM** — column names, types, and 5 sample rows improve SQL generation; **automatically includes splits table**
- **SQL retry loop** — LLM receives broken SQL + error and self-corrects, up to 3 attempts
- **Chart retry loop** — Chart rendering failures are automatically fixed by LLM and retried, up to 3 attempts; uses `render_chart_with_retries()` and `fix_chart_code` prompt
- **Collapsible schema** — Schema in sidebar displays data and splits tables in separate collapsible expanders
- **Model selector** — fetches live from provider API, filters out non-chat models; visibility controlled by `MODEL_SELECTION_POSSIBLE` env flag
- **Chat Mode** — `classify_intent()` routes each question; followup/general skip SQL entirely
- **Follow-up suggestions** — `generate_followup_suggestions()` returns 3 AI-suggested questions as clickable pills after each data answer
- **PDF export** — `build_pdf_export()` in `src/ui_utils.py`; per-answer download button in `app.py`
- **Business Glossary** — `business_glossary/default.md` injected into `generate_sql` and `formulate_answer` as `{business_glossary}`; **includes split-related terms**
- **Data Dictionary** — `data_dictionary/default.md` includes **split data column definitions**
- **SQL Browser** — `pages/sql_browser.py` with editor, sample queries, schema sidebar, CSV download
- **Log Viewer** — `pages/log.py` with level filtering, refresh, and clear
- **Chart via `exec()`** — generated code patched before exec to fix known LLM mistakes (e.g. `set_formatter` → `set_major_formatter`)
- **Password gate** — optional `APP_PASSWORD` prevents unauthenticated API cost abuse
- **`data.csv` baked into image** — no volume mount needed; deploy script handles updates
- **Garmin Connect Sync** — `src/garmin_client.py` handles authentication, pagination, **split data fetching**, and European decimal format conversion
- **Progress Display** — Text-only status updates with clear phase separation (X/Y format) and reset counters
- **Split Data Organization** — All data files in `data_files/` subfolder; splits linked to activities by `activity_id`
- **Raw Data Preservation** — Distances stored in meters; **LLM always converts to kilometres in answers**
- **Run Explorer** — Direct data browsing without LLM: paginated activities table, click to view splits, maps, and elevation profiles
- **Track Management** — Organize runs into named routes: view statistics, edit names, delete tracks with cascading cleanup and safety confirmation

---

## Standing Rules

- **Whenever `documentation/PROJECT.md` is updated, `README.md` must also be updated** to stay in sync. Both files are the public-facing and internal-facing views of the same project state — they must never diverge.
- **All data files must be in `data_files/` subfolder** — cleaner project structure
- **Raw distances remain in meters** — LLM always converts to kilometres in answers
- **Split data linked by `activity_id`** — foreign key relationship between activities and splits tables

---

## Key Documents (load for deeper detail)

- Full project docs: `documentation/PROJECT.md`
- Deployment guide: `documentation/DEPLOYMENT.md`
- Data dictionary: `data_dictionary/default.md` — **includes split data column definitions**
- Business glossary: `business_glossary/default.md` — **includes split-related terms**
- Prompt files: `prompts/*.md`
- Garmin client: `src/garmin_client.py` — **handles split data fetching and sync**
- Deprecated/historical docs: `documentation/_deprecated/` (ignore when updating docs)
