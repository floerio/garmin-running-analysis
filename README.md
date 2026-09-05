# 🏃 Garmin Running Analysis

A personal AI-powered data assistant for Garmin running data. Ask questions in plain English — the app generates SQL, queries your data with DuckDB, writes a clear answer, and renders a chart automatically.

**Live demo:** [ofl-running.duckdns.org](https://ofl-running.duckdns.org) *(password protected)*

---

## Features

- 💬 **Chat interface** — ask questions in plain English about your running history
- 🤖 **LLM-powered SQL** — automatically generates and self-corrects DuckDB SQL queries
- 📊 **Auto charts** — matplotlib charts generated and rendered per answer
- 📄 **PDF export** — download any answer (question + text + chart + SQL) as a PDF
- 💡 **Follow-up suggestions** — AI-generated clickable question pills after each answer
- 🔀 **Chat Mode** — intent classification routes follow-up questions without re-running SQL

- 🔎 **SQL Browser** — write and run DuckDB SQL directly against your data
- 📋 **Log Viewer** — view and filter the app log in-browser
- 🔀 **Model selector** — switch between available LLMs at runtime (when enabled via flag)
- ✏️ **Runtime-editable prompts** — edit all AI prompts via the Config page without code changes
- 📚 **Business Glossary** — domain terms injected into prompts for better SQL generation

- 📥 **Data upload** — upload Garmin CSV or ZIP files to merge new activities (duplicates skipped, European decimal support)
- 🔄 **Garmin Connect sync** — automatically fetch and sync your latest activities from Garmin Connect with text-only progress updates
- 🔄 **Full data reload** — completely refresh your dataset from Garmin Connect with backup
- 📤 **Data download** — download current dataset as CSV
- 📁 **Data folder organization** — all data files stored in `data_files/` subfolder for cleaner structure
- 📊 **Split data support** — full support for Garmin split/lap data with separate `splits.csv` and `splits.parquet` files
- 📊 **SQL uses splits** — questions like "analyse my last run" now automatically use split data for detailed analysis
- 🔎 **SQL Browser splits support** — can now query the splits table directly
- 🏃 **Run Explorer** — browse activities in a paginated table, click to view splits, maps, and elevation profiles (no LLM required)
- 🗺️ **Track Management** — organize runs into named routes, view statistics, edit names, delete tracks with safety confirmation
- 📊 **Collapsible schema** — view data and splits table schemas in separate collapsible sections with column counts
- 🕓 **Conversation history** — multi-turn questions with full context
- 📋 **Prompt history** — persisted across sessions, re-run with one click
- 🔒 **Password gate** — optional login screen for public deployments
- 🔄 **Chart retry mechanism** — chart rendering errors are automatically fixed and retried (3 attempts, like SQL)
- 📈 **Clean progress display** — text-only status updates with X/Y format

---

## Stack

| Layer | Technology |
|---|---|
| UI | [Streamlit](https://streamlit.io) |
| Query engine | [DuckDB](https://duckdb.org) |
| LLM | OpenAI-compatible API (Mistral, Claude, GPT, …) |
| Charts | matplotlib |
| PDF export | ReportLab |
| Data | Garmin Connect CSV export with split/lap data |

---

## Quick Start

**Prerequisites:** Python 3.14+, an OpenAI-compatible API key, and Garmin Connect credentials for sync functionality

```bash
git clone git@iteragit.iteratec.de:ofl/garmin-running-analysis.git
cd garmin-running-analysis

python3 -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Create a `.env` file:
```env
OPENAI_API_KEY=<your-key>
OPENAI_BASE_URL=https://api.mistral.ai/v1
OPENAI_MODEL=mistral-medium-latest
APP_PASSWORD=<optional-password>
# MODEL_SELECTION_POSSIBLE=true   # Show model selector on Config page
GARMIN_EMAIL=<your-email>              # Required for Garmin Connect sync
GARMIN_PASSWORD=<your-password>        # Required for Garmin Connect sync
```

Launch the web UI:
```bash
streamlit run app.py
```

Or use the CLI:
```bash
python -m src.query_assistant "how many runs have I done?"
python -m src.query_assistant "show my total distance per month"
```

Run tests:
```bash
python run_tests.py              # Run all tests
python run_tests.py -v           # Run with verbose output
python run_tests.py --cov       # Run with coverage analysis
```

---

## How It Works

```
User Question
     │
     ▼
1. ensure_parquet()            CSV → Parquet (only when data.csv is newer)
     │
     ▼
2. get_schema()                Column names, types + 5 sample rows → passed to LLM
     │
     ▼
[Chat Mode ON?]
     ├─ classify_intent()      LLM classifies: data_question / followup / general
     │   ├─ followup           → formulate_followup_answer()  (no SQL)
     │   ├─ general            → formulate_general_answer()   (no SQL)
     │   └─ data_question      → continues below
     │
     ▼
3. generate_sql()              LLM generates DuckDB SQL (temperature=0)
     │
     ▼
4. run_query()                 DuckDB executes SQL → DataFrame
     │  on error               fix_sql() → LLM self-corrects, retries up to 3×
     │
     ▼
5. format_result_for_prompt()  Truncates to 200 rows before LLM injection
     │
     ▼
6. formulate_answer()          LLM writes structured answer (Facts / Summary / Analysis / Suggestions)
     │
     ▼
7. generate_chart_code()       LLM decides if a chart is useful, returns matplotlib code
     │
     ▼
   render_chart_with_retries() Code patched + executed, Figure returned
     │  on error               fix_chart_code() → LLM self-corrects, retries up to 3×
     │
     ▼
8. generate_followup_suggestions()  3 AI-suggested follow-up questions rendered as pills
```

---

## Data

Garmin Connect running export with 358 activities (Oct 2023 – Aug 2026), including:
distance, pace, heart rate, cadence, power, elevation, stride length, and more.

Locations: Hamburg, Gremersdorf, Kungälv.

---

## Configuration

| Variable | Description |
|---|---|
| `OPENAI_API_KEY` | API key for your LLM provider |
| `OPENAI_BASE_URL` | Provider base URL (e.g. `https://api.mistral.ai/v1`) |
| `OPENAI_MODEL` | Default model (e.g. `mistral-medium-latest`) |
| `APP_PASSWORD` | Optional — enables password gate in the web UI |
| `MODEL_SELECTION_POSSIBLE` | Set to `true` to show model selector on the Config page |
| `GARMIN_EMAIL` | Required for Garmin Connect sync |
| `GARMIN_PASSWORD` | Required for Garmin Connect sync |

Any OpenAI-compatible provider works.

### Data Management
- **Garmin Connect Sync**: Automatically fetch and sync your latest activities directly from Garmin Connect (no manual export needed)
- **Upload**: Merge new Garmin CSV data via the Config page. Accepts `.csv` or `.zip` (ZIP must contain exactly one CSV). Duplicates (based on `Date + Title + Activity Type`) are automatically skipped.
- **Download**: Export your current dataset as CSV from the Config page.

### Prompt System
All LLM prompts are stored as Markdown files in `prompts/` and can be edited at runtime via the Config page. User overrides are saved to `prompts/user/` (gitignored); originals are never modified.

### Visual style
All UI icons use Streamlit's `:material/icon_name:` syntax (Google Material Symbols) — no emoji in the interface. The Streamlit running indicator is hidden for a cleaner look.

---

## Deployment

The app is containerized and deployed to a Hetzner VPS via GitLab Container Registry and Traefik.

```bash
./deployment_docker/deploy.sh   # build (linux/amd64) → push GitLab Registry → pull & restart on VPS
```

### Token Persistence

Garmin OAuth tokens are persisted across container restarts via a Docker volume mount.
The tokens are stored in `~/apps/garmin-running-analysis/garmin_tokens/` on the VPS.

**To get fresh tokens (when authentication fails):**
```bash
.venv/bin/python get_garmin_tokens.py --copy-to-vps ht2
```

### Log Persistence

Application logs are persisted to `~/apps/garmin-running-analysis/logs/app.log` on the VPS
via a Docker volume mount. View logs with:
```bash
cat ~/apps/garmin-running-analysis/logs/app.log
tail -f ~/apps/garmin-running-analysis/logs/app.log
```

See [documentation/DEPLOYMENT.md](documentation/DEPLOYMENT.md) for the full setup guide.

---

## Project Structure

```
garmin-running-analysis/
├── app.py                        # Thin orchestrator: auth, startup cache, st.navigation()
├── pages/
│   ├── chat.py                   # Main chat UI
│   ├── config.py                 # Config page (model, prompts, queries, data, glossary)
│   ├── log.py                    # Log viewer page
│   ├── login.py                  # Login page (when APP_PASSWORD is set)
│   ├── sql_browser.py            # SQL Browser page
│   └── run_explorer.py           # Run Explorer: browse activities, view splits, maps, and elevation profiles
│   └── track_management.py       # Track Management: organize runs into routes, view and edit tracks
├── src/
│   ├── core.py                   # Shared logic: DuckDB, LLM calls, chart rendering
│   ├── prompt_manager.py         # Prompt loading, saving, rendering, reverting
│   ├── query_manager.py          # Pre-defined query management
│   ├── data_dictionary_manager.py
│   ├── business_glossary_manager.py
│   ├── ui_utils.py               # Shared UI helpers: password gate, prompt history, PDF export
│   └── query_assistant.py        # CLI entry point
├── prompts/                      # AI prompt files (Markdown, {placeholder} syntax)
│   ├── sql_guidelines.md
│   ├── generate_sql.md
│   ├── fix_sql.md
│   ├── generate_chart_code.md
│   ├── fix_chart_code.md
│   ├── formulate_answer.md
│   ├── suggest_followups.md
│   ├── chat_intent.md
│   ├── chat_followup.md
│   ├── chat_general.md
│   └── user/                     # User overrides (gitignored)
├── queries/
│   ├── default_queries/          # query_1.md … query_5.md
│   └── user/                     # User overrides (gitignored)
├── data_dictionary/
│   └── default.md
├── business_glossary/
│   └── default.md
├── data_files/                   # Data subfolder for cleaner structure
│   ├── data.csv                  # Garmin running export (baked into Docker image)
│   ├── data.parquet              # Auto-generated from data.csv
│   ├── splits.csv                # Split/lap data for each activity
│   └── splits.parquet            # Auto-generated from splits.csv
├── requirements.txt
├── deployment_docker/
│   ├── Dockerfile
│   ├── docker-compose.yml       # Volume mounts for garmin_tokens/ and logs/
│   └── deploy.sh
├── get_garmin_tokens.py         # Get Garmin OAuth tokens and deploy to VPS
└── documentation/
    ├── PROJECT.md                # Detailed project documentation
    ├── DEPLOYMENT.md             # Deployment guide
    └── feature_list/             # Feature backlog
```

---

## License

Personal project — not intended for public reuse.
