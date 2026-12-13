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


- 🔄 **Garmin Personal API sync** — automatically fetch and sync your latest activities from Garmin's official Personal API with progress bar
- 🔄 **Full data reload** — completely refresh your dataset from Garmin Personal API with `--rebuild` flag
- 🔄 **Limited sync** — sync only N most recent activities with `--limit N` flag for testing
- 📤 **Data download** — download current dataset as Parquet
- 📁 **Data folder organization** — all data files stored in `data/` folder for cleaner structure
- 📊 **Split data support** — full support for Garmin split/lap data with `splits.parquet`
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
| Data | Garmin Personal API |

---

## Quick Start

**Prerequisites:** Python 3.14+, an OpenAI-compatible API key, and a Garmin Personal API key for sync functionality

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
GARMIN_PERSONAL_API_KEY=<your-personal-api-key>  # Required for Garmin Personal API sync
```

**Get your Personal API key:**
1. Go to: https://connect.garmin.com/app/settings/personalApiToken
2. Click "Create Personal API Key"
3. Copy the key to your `.env` file

Launch the web UI:
```bash
streamlit run app.py
```

Or use the CLI for sync:
```bash
# Full rebuild with all activities
python -m src.garmin_sync --rebuild

# Rebuild with only 100 most recent activities (for testing)
python -m src.garmin_sync --rebuild --limit 100

# Incremental sync (new activities only)
python -m src.garmin_sync

# Skip GPX downloads (faster)
python -m src.garmin_sync --rebuild --no-gpx
```

Or query your data:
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

## Data Sync Flow

The app uses Garmin's **official Personal API**. Here's how the data flows:

### Rebuild Process
1. **Authenticate** – Your Personal API key is exchanged for a secure bearer token
2. **Cleanup** – Existing data files are deleted for a fresh start
3. **Fetch Activity List** – Garmin API returns your activities (most recent first)
4. **Process Each Activity** – For each activity:
   - Fetch full details (date, distance, duration, HR, etc.)
   - Download ZIP file containing FIT data
   - Extract splits/laps from the FIT file
   - Optionally: Convert FIT to GPX for map display
5. **Save Data** – All data is saved to Parquet files for fast querying

### Output Files
| File | Purpose | Format |
|------|---------|--------|
| `data/data_files/data.parquet` | Activities data (date, distance, time, HR, etc.) | Table |
| `data/data_files/splits.parquet` | Split/lap data (split times, pace, HR per km/mile) | Table |
| `data/data_files/gpx_files/*.gpx` | GPS track data for map display | GPS Exchange Format |
| `data/data_files/gpx_metadata.parquet` | Quick lookup of GPX file properties | Table |

### Key Features
- **Direct API integration** – Data flows directly from Garmin Personal API to Parquet
- **FIT to GPX conversion** – Personal API provides FIT files, which are auto-converted to GPX
- **Rate limited** – Garmin allows 100 API calls/minute, large syncs take time
- **Progress tracking** – Visual progress bar in Streamlit, text updates in CLI

---

## How It Works

```
User Question
     │
     ▼
1. load_parquet()            Load data from Parquet files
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

Data is fetched from **Garmin Personal API**.

The app includes comprehensive running data:
- Distance, pace, heart rate, cadence, power, elevation, stride length, and more
- Split/lap data for detailed analysis
- GPS track data for map visualization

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
| `GARMIN_PERSONAL_API_KEY` | **Recommended** – Personal API key from https://connect.garmin.com/app/settings/personalApiToken |

Any OpenAI-compatible provider works.

### Data Management
- **Garmin Personal API Sync**: Automatically fetch and sync your activities directly from Garmin's official Personal API. No manual export needed. Supports `--rebuild` for full refresh and `--limit N` for testing with a subset.
- **Download**: Export your current dataset as Parquet from the Config page.

### Prompt System
All LLM prompts are stored as Markdown files in `data/prompts/` and can be edited at runtime via the Config page. User overrides are saved to `data/prompts/user/` (gitignored); originals are never modified.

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
The tokens are stored in `~/apps/garmin-running-analysis/data/garmin_tokens/` on the VPS.

**To get fresh tokens (when authentication fails):**
```bash
.venv/bin/python get_garmin_tokens.py --copy-to-vps ht2
```

### Log Persistence

Application logs are persisted to `~/apps/garmin-running-analysis/data/logs/app.log` on the VPS
via a Docker volume mount. View logs with:
```bash
cat ~/apps/garmin-running-analysis/data/logs/app.log
tail -f ~/apps/garmin-running-analysis/data/logs/app.log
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
│   ├── query_assistant.py        # CLI entry point
│   ├── garmin_sync.py            # CLI sync interface
│   ├── garmin_personal_api_client.py  # Garmin Personal API wrapper
│   └── data_sync.py              # Data sync logic (API → Parquet)
├── data/                         # All app data
│   ├── data_files/               # Data subfolder for cleaner structure
│   │   ├── data.parquet          # Activities data from Garmin Personal API
│   │   ├── splits.parquet        # Split/lap data from Garmin Personal API
│   │   ├── gpx_files/            # GPX track files (converted from FIT)
│   │   └── gpx_metadata.parquet # GPX file metadata
│   ├── prompts/                  # AI prompt files (Markdown, {placeholder} syntax)
│   │   ├── sql_guidelines.md
│   │   ├── generate_sql.md
│   │   ├── fix_sql.md
│   │   ├── generate_chart_code.md
│   │   ├── fix_chart_code.md
│   │   ├── formulate_answer.md
│   │   ├── suggest_followups.md
│   │   ├── chat_intent.md
│   │   ├── chat_followup.md
│   │   ├── chat_general.md
│   │   └── user/                 # User overrides (gitignored)
│   ├── queries/
│   │   ├── default_queries/      # query_1.md … query_5.md
│   │   └── user/                 # User overrides (gitignored)
│   ├── data_dictionary/
│   │   └── default.md
│   ├── business_glossary/
│   │   └── default.md
│   └── garmin_tokens/            # Garmin OAuth tokens
├── requirements.txt
├── deployment_docker/
│   ├── Dockerfile
│   ├── docker-compose.yml       # Volume mounts for data/garmin_tokens/ and data/logs/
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
