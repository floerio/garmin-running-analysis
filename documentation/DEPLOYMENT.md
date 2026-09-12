# Deployment

The Garmin Running Analysis app is deployed as a Streamlit web app, containerized with Docker,
and served over HTTPS via an existing Traefik reverse proxy on a shared Hetzner VPS.

**Live URL:** https://ofl-running.duckdns.org
**Protected by password** (see `APP_PASSWORD` below).

---

## Infrastructure Overview

| Item | Value |
|---|---|
| Server | Hetzner VPS, SSH alias `ht2` (`46.224.167.17`) |
| SSH user | `peter` |
| App directory on server | `~/apps/garmin-running-analysis` |
| Domain | `ofl-running.duckdns.org` (free DuckDNS subdomain → server IP) |
| Reverse proxy | Traefik, container `traefik` (shared with other projects on the same box) |
| TLS | Automatic via Let's Encrypt (HTTP-01 challenge, handled by Traefik) |
| Container runtime | Docker v29, orchestrated with `docker compose` (plugin v5.5) |
| Image registry | `registry.iteragit.iteratec.de/ofl/garmin-running-analysis:latest` (GitLab) |
| Restart policy | `unless-stopped` (auto-restarts on crash/reboot) |

### Why Traefik instead of a fresh nginx setup?

The VPS already runs Traefik for other projects, bound to ports 80/443.
Rather than installing a second reverse proxy (port conflict) or requiring root/sudo access
(not available for `peter`), the existing Traefik container is connected to a shared Docker
network called `proxy`.

Our app's container joins that same `proxy` network and exposes itself to Traefik via Docker
labels (see `deployment_docker/docker-compose.yml`). Traefik auto-discovers it, requests a Let's Encrypt cert for
`ofl-running.duckdns.org`, and routes HTTPS traffic to it — no manual nginx/certbot config needed.

---

## Files on the Server

The app directory `~/apps/garmin-running-analysis/` contains only:

| File | Purpose |
|---|---|
| `deployment_docker/docker-compose.yml` | Defines the `app` service, Traefik routing labels, and the external `proxy` network |
| `.env` (**not in git**) | Production secrets: `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `OPENAI_MODEL`, `APP_PASSWORD`, `DOMAIN`, `GARMIN_EMAIL`, `GARMIN_PASSWORD` |
| `.env_example` | Documents required variables without real values |
| `data_files/` | Persisted Garmin activity, split, track, and GPX metadata data (survives container rebuilds; NOT in Docker image) |
| `data_files/gpx_files/` | Persisted GPX files for map display (survives container rebuilds; NOT in Docker image) |
| `garmin_tokens/` | Persisted Garmin OAuth tokens (survives container rebuilds) |
| `logs/app.log` | Application log file (persisted outside container) |
| `DEPLOYMENT.md` | This file |

The image is built locally and pushed to the GitLab registry via `deployment_docker/deploy.sh`. The server only
needs `deployment_docker/docker-compose.yml` and `.env` — no source code or data files live on the server.
The Docker image creates empty `data_files/` directory; all data comes from volume mounts on the VPS.

### Data Persistence During Deployment

When you deploy a new image, **some data persists** while **other data is replaced**:

| Data Type | Location on VPS | Container Path | Persists Across Deployments? | Notes |
|-----------|-----------------|----------------|-----------------------------|-------|
| **Garmin tokens** | `~/apps/garmin-running-analysis/garmin_tokens/` | `/root/.garminconnect` | ✅ **Yes** | OAuth tokens for Garmin Connect API |
| **Application logs** | `~/apps/garmin-running-analysis/logs/` | `/app/logs` | ✅ **Yes** | `app.log` with all application logs |
| **GPX files** | `~/apps/garmin-running-analysis/data_files/gpx_files/` | `/app/data_files/gpx_files` | ✅ **Yes** | Downloaded GPX files for map display |
| **Activity data** | `~/apps/garmin-running-analysis/data_files/` | `/app/data_files` | ✅ **Yes** | `data.parquet`, `splits.parquet`, `gpx_metadata.parquet` |
| **Track data** | `~/apps/garmin-running-analysis/data_files/` | `/app/data_files` | ✅ **Yes** | `tracks.parquet`, `track_assignments.parquet` |
| **Environment file** | `~/apps/garmin-running-analysis/.env` | Loaded into container env | ✅ **Yes** | Configuration file (changes require container restart) |
| **Application code** | N/A | In container | ❌ **No** | Updated from Docker image |
| **Dependencies** | N/A | In container | ❌ **No** | Updated from Docker image |

**Summary:** All your personal data (activities, tracks, GPX files, tokens, logs) **survives** deployments. Only the application code and dependencies are updated from the new image.

### Run Explorer Feature

The **Run Explorer** page (accessible from the sidebar) allows users to:
- Browse all activities in a paginated table (15 per page, sorted by date descending)
- Click any row to view its split data below
- Navigate through pages using the pagination controls
- View all activity and split columns with proper formatting (Distance in km, Time in HH:MM:SS, Pace in MM:SS)
- View interactive maps for runs with GPS data (GPX files downloaded on-demand)
- View elevation profiles showing height vs. distance for each run
- Assign runs to tracks for route organization

The **Track Management** page (accessible from the sidebar) allows users to:
- View all tracks with statistics (number of assigned activities, creation date)
- Edit track names
- Delete tracks with safety confirmation (also removes all activity assignments)
- View track maps with automatic zooming

These features **do not require LLM** — they read directly from the parquet files using DuckDB, and download GPX files from Garmin Connect when requested.

---

## Security

- **Password gate**: the app requires a password (`APP_PASSWORD` env var) before granting access.
  This prevents unauthenticated users from triggering API calls at your expense.
- **Secrets never committed to git**: `.env` lives only on the server (`~/apps/garmin-running-analysis/.env`,
  file mode `600`). `.env_example` in the repo documents the required variables without real values.
- **HTTPS everywhere**: Traefik terminates TLS and redirects HTTP → HTTPS.

---

## Deploy: Code Changes

From your local machine, in the project directory:

```bash
./deployment_docker/deploy.sh
```

This script:
1. Builds the Docker image locally (`--platform linux/amd64`)
2. Pushes it to the GitLab Container Registry
3. SSHes into the VPS, pulls the new image, and restarts the container

---

## Day-to-Day Operations

```bash
# Tail live logs
ssh ht2 "docker logs garmin-running-analysis -f"

# Restart the container
ssh ht2 "cd ~/apps/garmin-running-analysis && docker compose restart"

# Check status
ssh ht2 "docker ps | grep garmin"

# Stop and remove the container
ssh ht2 "cd ~/apps/garmin-running-analysis && docker compose down"
```

### Updating secrets (API key, password, etc.)

```bash
ssh ht2
nano ~/apps/garmin-running-analysis/.env
cd ~/apps/garmin-running-analysis && docker compose up -d   # recreates container with new env
```

### Updating data on the server

All data files are persisted directly in `~/apps/garmin-running-analysis/data_files/` and mounted into the
container at build time via `COPY data_files/ ./data_files/` in the `deployment_docker/Dockerfile`. To update them:

```bash
scp -r data_files/ ht2:~/apps/garmin-running-analysis/
./deployment_docker/deploy.sh   # rebuilds and redeploys with the new data
```

### Garmin Token Persistence

Garmin OAuth tokens are persisted in `~/apps/garmin-running-analysis/garmin_tokens/` on the VPS and mounted to
`/root/.garminconnect/` in the container. This allows the app to maintain authentication across container restarts.

**To get fresh tokens:**
```bash
cd /Users/oliver/Projects/garmin-running-analysis
.venv/bin/python get_garmin_tokens.py --copy-to-vps ht2
```

This script:
1. Authenticates with Garmin Connect using `GARMIN_EMAIL` and `GARMIN_PASSWORD` from `.env`
2. Saves tokens to `./garmin_tokens/`
3. Copies them to the VPS
4. Restarts the container

### Viewing Application Logs

Application logs are persisted to `~/apps/garmin-running-analysis/logs/app.log` on the VPS via a volume mount.

```bash
# View logs
ssh ht2 "cat ~/apps/garmin-running-analysis/logs/app.log"

# Tail live logs
ssh ht2 "tail -f ~/apps/garmin-running-analysis/logs/app.log"

# Clear logs
ssh ht2 "echo '' > ~/apps/garmin-running-analysis/logs/app.log"
```

You can also view logs through the Streamlit **Log Viewer** page.

### Certificate renewal

Handled automatically by Traefik — no action needed.

---

## Known Limitations / Future Improvements

- No automated CI/CD — deployment is manual via `deployment_docker/deploy.sh`.
- No per-user rate limiting on OpenAI calls — the password gate prevents unauthenticated access,
  but a single authenticated user could still run up API costs with many questions.
- **Garmin API rate limits**: Since March 2026, Garmin's SSO login endpoints are blocked at the Cloudflare level.
  Token persistence allows the app to continue working with existing tokens (valid for ~1 year).
  To get new tokens, use `get_garmin_tokens.py` from a residential IP (not cloud/VPS).
