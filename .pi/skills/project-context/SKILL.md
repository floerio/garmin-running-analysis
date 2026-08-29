---
name: project-context
description: "[REQUIRED] Always load at the start of every session for this project. Provides full context about the garmin-running-analysis project: what it is, its architecture, tech stack, file layout, data schema, deployment setup, and coding conventions. Load this before doing any work in this repository."
---

# Garmin Running Analysis — Project Context

## What This Project Is

A personal AI-powered data assistant for Garmin running data, built by Oliver Floericke. Users ask natural language questions; the app generates DuckDB SQL, queries the data, formulates a plain-English answer, and renders a matplotlib chart automatically.

- **Live demo:** https://ofl-running.duckdns.org *(password protected)*
- **GitLab repo:** `git@iteragit.iteratec.de:ofl/garmin-running-analysis.git`

---

## Tech Stack

| Layer | Technology |
|---|---|
| UI | Streamlit (`app.py` + `pages/config.py`) |
| Query engine | DuckDB (queries `data.parquet`) |
| LLM | OpenAI-compatible API (default: Mistral via `https://api.mistral.ai/v1`) |
| Charts | matplotlib (`exec()`-based, headless `Agg` backend) |
| Data | Garmin Connect CSV export → auto-converted to Parquet |
| Deployment | Docker → GHCR → Hetzner VPS via Traefik reverse proxy |

---

## Project File Layout

```
ofl-running-analysis/
├── app.py                    # Streamlit main chat UI (password gate, conversation history, chart toggle)
├── pages/
│   └── config.py             # Config page: model selector, data upload/download, prompt & query editor
├── src/
│   ├── core.py               # ALL shared logic: DuckDB, LLM calls, chart rendering
│   ├── prompt_manager.py     # Prompt loading, saving, rendering, reverting
│   ├── query_manager.py      # Pre-defined query loading/saving
│   └── query_assistant.py    # CLI entry point
├── prompts/                  # LLM prompt files (Markdown, {placeholder} syntax)
│   ├── sql_guidelines.md     # Shared DuckDB SQL rules block
│   ├── generate_sql.md       # SQL generation ({question}, {schema}, {sql_guidelines}, {history_section})
│   ├── fix_sql.md            # SQL fixing ({sql}, {error}, {schema}, {sql_guidelines})
│   ├── generate_chart_code.md# Chart code generation ({question}, {result_str})
│   ├── formulate_answer.md   # Answer formulation ({question}, {result_str}, {history_section})
│   └── user/                 # User overrides (gitignored, never modify originals)
├── queries/
│   ├── default_queries/      # query_1.md … query_5.md (pre-defined sidebar queries)
│   └── user/                 # User overrides (gitignored)
├── data_dictionary/
│   └── default.md            # YAML data dictionary (all column names, types, descriptions)
├── data.csv                  # Garmin running export (source of truth, baked into Docker image)
├── data.parquet              # Auto-generated from data.csv on startup
├── documentation/
│   ├── PROJECT.md            # Full project documentation
│   └── DEPLOYMENT.md         # Full deployment guide
├── Dockerfile
├── docker-compose.yml
├── deploy.sh                 # One-command deploy: build → push GHCR → pull & restart on VPS
├── requirements.txt          # openai, duckdb, pandas, python-dotenv, matplotlib, streamlit
└── .pi/skills/               # AI coding agent skills
```

---

## Pipeline (How a Question Is Answered)

```
User Question
  → ensure_parquet()          CSV→Parquet if data.csv is newer
  → get_schema()              Column names/types + 5 sample rows → context for LLM
  → generate_sql()            LLM writes DuckDB SQL (temperature=0)
  → run_query_with_retries()  DuckDB executes SQL; on error calls fix_sql() up to 3×
  → formulate_answer()        LLM writes plain-English answer
  → generate_chart_code()     LLM returns matplotlib code or None
  → render_chart()            exec() with df, plt, pd, np, FuncFormatter in scope
```

All LLM calls use the currently selected model (switchable at runtime via Config page).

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

- **Python 3.9 compatible** — use `Optional[X]` from `typing`, not `X | Y`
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
- **Model selector** — fetches live from provider API, filters out non-chat models
- **Chart via `exec()`** — generated code patched before exec to fix known LLM mistakes (e.g. `set_formatter` → `set_major_formatter`)
- **Password gate** — optional `APP_PASSWORD` prevents unauthenticated API cost abuse
- **`data.csv` baked into image** — no volume mount needed; deploy script handles updates

---

## Key Documents (load for deeper detail)

- Full project docs: `documentation/PROJECT.md`
- Deployment guide: `documentation/DEPLOYMENT.md`
- Data dictionary: `data_dictionary/default.md`
- Business glossary: `business_glossary/default.md`
- Prompt files: `prompts/*.md`
- Feature backlog: `documentation/feature_list/OVERVIEW.md`
