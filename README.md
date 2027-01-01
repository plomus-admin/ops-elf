# 🧶 Ugly Sweater Ops Elf

**A personal agent that lives on a Fly.io Sprite, reads your GitHub failures through Sprites connectors every morning, and hangs the results on a gloriously tacky knitted sweater dashboard.**

> Built for **Fly.io Hack-mas 2026** (Dec 26, 2026 – Jan 1, 2027) · runs on **Sprites 2** · uses **2 Sprites connectors** (`github` + `openrouter`) · zero third-party dependencies (Python standard library only)

| 🎄 Submission links | |
|---|---|
| **Code** | `https://github.com/plomus-admin/ops-elf` *(public repo)* |
| **Demo** | **https://ops-elf-cauoe.sprites.app/** *(public Sprite URL, live on Sprites 2)* |
| **Post (tagging @flydotio)** | **https://x.com/plomus_official/status/2138803564759986662** *(X · @plomus_official · posted 2027-01-01)* |

> **Live, verified 2027-01-01 09:58 KST (commit `3ad5971`)**: `curl -s https://ops-elf-cauoe.sprites.app/api/status` → `"mode": "live"`, connectors `github` + `openrouter` both `connected`, `"sweater": "green"` (`NICE CI` — 3 repos checked, 0 failed runs, 1 open issue), 3-line summary from `openrouter · nvidia/nemotron-3.5-super-vl:free` (`cost_usd: 0.0`), `warnings: []`. Try it: `curl -s https://ops-elf-cauoe.sprites.app/api/status | python3 -m json.tool`
> **X post (tagged @flydotio)**: https://x.com/plomus_official/status/2138803564759986662 — follow-up replies carry the code link and the `/api/status` proof.

---

## What it does

Every morning at **07:00 KST**, the Sprite wakes up on a cron automation and:

1. **Reads GitHub through the `github` connector** — failed Actions runs (`/repos/{owner}/{repo}/actions/runs?status=failure`) and open issues for the repos you choose.
2. **Asks the `openrouter` connector** for a **3-line breakfast summary** plus one line of *"Today's Elf Wisdom"* (a cheerfully passive-aggressive holiday one-liner).
3. **Knits the answer onto a sweater-shaped web dashboard:**
   - 🔴 **The entire sweater turns red** if at least one CI run is failing — *NAUGHTY CI*
   - 🟢 **The entire sweater turns green** when everything is green — *NICE CI*
   - a blinking pixel **Rudolph** (nose blinks), a pixel **Christmas tree** with checkbox ornaments, a string of blinking **fairy lights**, a **"Day N of Hack-mas" ribbon**, the 3-line summary card, the Elf Wisdom card, a Naughty List (failed runs) and a Wishlist (open issues).
4. Shows **live connector badges** in the form of a `sprite-env connectors list` terminal — proving the keys stay off the Sprite.

### Screenshots

| 🔴 NAUGHTY CI — failed runs → red sweater | 🟢 NICE CI — all green → green sweater |
|---|---|
| ![Red sweater dashboard](preview_red.png) | ![Green sweater dashboard](preview_green.png) |

*Both captured from the live server (`python3 server.py --demo`) at 1120 px. The demo build ships with mock data so anyone can see both states without keys: press **😈 BREAK CI (DEMO RED)** / **🎁 FIX CI (DEMO GREEN)**.*

---

## Why it is a real (not a demo-only) agent

- **It actually runs daily.** A Sprites 2 automation (`0 7 * * *`, `Asia/Seoul`) wakes the Sprite, runs `run_ops_elf.sh` → `server.py --once` and lets it go back to sleep afterwards (`sleep_if_woken`). The snapshot persists in `state/snapshot.json`; the dashboard serves the latest snapshot and picks up new morning runs automatically.
- **It uses Sprites connectors for real work** — not "hello world":
  - `github` — a Sprites **Custom API** connector named `github` (points at `https://api.github.com` with a read-only fine-grained PAT stored in the Fly.io organization; policy allow-list `/repos/*`, `/user/repos*`): Actions runs + issues (read-only paths).
  - `openrouter` — a Sprites **API-key** connector (BYOK OpenRouter key): the 3-line summary + elf wisdom. If the LLM is unavailable (missing, denied, or the key has no credit) it degrades gracefully to a rule-based summary (the sweater still works).
- **It is ugly on purpose.** The Ugliest Sweater Award goes to "the most gloriously tacky agent anyone builds: interface, design, concept" — red/green knit texture, Comic Sans, CSS-only blinkenlights, pixel Rudolph, a ribbon, and a "TODAY'S ELF WISDOM · 오늘의 엘프 한마디" card.

---

## Architecture

```
                 ┌──────────────────────────────── Fly.io Sprite: ops-elf (Sprites 2) ───────────────────────────────┐
 07:00 KST       │                                                                                                    │
 Sprites ───────►│  run_ops_elf.sh  ──►  server.py --once                                                             │
 automation      │                          │                                                                         │
                 │                          ├─ 1. discover connectors:  GET http://sprite.internal/v1/gateway/list    │
                 │                          │      (same list as `sprite-env connectors list`)                       │
                 │                          │                                                                         │
                 │                          ├─ 2. github connector ──► gateway ──► api.github.com                     │
                 │                          │      GET …/v1/gateway/github/<conn_id>/repos/{o}/{r}/actions/runs?status=failure
                 │                          │      GET …/v1/gateway/github/<conn_id>/repos/{o}/{r}/issues?state=open   │
                 │                          │      (NO Authorization header — the gateway holds the stored token)   │
                 │                          │                                                                         │
                 │                          ├─ 3. openrouter connector ──► gateway ──► openrouter.ai                   │
                 │                          │      POST …/v1/gateway/openrouter/<conn_id>/v1/chat/completions        │
                 │                          │      → {"lines": [3 strings], "wisdom": "..."}                         │
                 │                          │                                                                         │
                 │                          └─ 4. state/snapshot.json  ──────────────────────────────┐               │
                 │                                                                                    ▼               │
  browser ──────►│  http service (port 8080)  server.py  ──►  renders public/index.html with the snapshot          │
                 │      GET /  ·  GET /api/status  ·  POST /api/run  ·  GET /api/healthz  ·  GET /api/share          │
                 └────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

**Layers**

| Piece | Purpose |
|---|---|
| `server.py` | One file, stdlib only: connector discovery, GitHub collector, OpenRouter summariser, snapshot store, server-side HTML renderer, HTTP API, CLI (`--demo`, `--once`, `--dump-html`, `--show`). |
| `public/index.html` | Single-file dashboard (zero external JS/CSS/fonts/images). Knit-pattern CSS, inline SVG pixel Rudolph & tree, CSS-only animations, client-side countdown and copy-X-post button. |
| `run_ops_elf.sh` | The morning job: `server.py --once` with logging to `state/cron.log`. |
| `cron.example` | Sprites 2 automation command (recommended) + HTTP API + classic crontab variant. |
| `sprite-setup.md` | Copy-paste deployment guide: Sprite creation → connectors → access policy → service → public URL → 07:00 KST automation. (Korean, with all commands verbatim.) |
| `Dockerfile` | Optional: run the same dashboard as a plain container. Not needed on a Sprite. |
| `tests/test_elf.py` | 16 offline tests (unittest, mocked gateway) covering connector parsing (incl. Custom API connectors and BYOK `auth_style`), GitHub parsing, OpenRouter parsing (reasoning-off payload, free-model fallback), live pipeline, fallbacks, rendering (live hides demo buttons + raw warnings), escaping. |

---

## Connector security (the part Fly.io actually cares about)

Sprites connectors are **deny-by-default**: a connector with no access policy refuses every Sprite, and the credential is stored in your organization, never on the Sprite. Ugly Sweater Ops Elf is built around that:

- **No secret ever touches the Sprite or this repo.** There is no code path that reads a GitHub/OpenRouter token; requests to the gateway deliberately carry **no `Authorization` header** (`http_json()` in `server.py`). The gateway authenticates the calling Sprite by its identity and injects the stored credential.
- **Deny-by-default respected, never bypassed.** If the policy does not match this Sprite, the gateway answers `401/403`; the app reports it honestly in the UI (`connector denied: check the connector's access policy / name prefix 'ops-elf'`) and in `/api/status` as `restricted` / `missing` — it never falls back to asking for a raw key.
- **Least privilege in the dashboard:** grant only Sprites whose name starts with `ops-elf` (Name Prefix), leave **Allow all sprites** OFF. For tighter path control, the Connectors API supports endpoint allow-/block-lists (e.g. allow `/repos/*` and `/user/repos` only for GitHub; `/v1/chat/completions` only for OpenRouter).
- **Public URL safety:** the demo is read-only by default. `POST /api/run` in live mode is rate-limited (1 run / 20 s) and `POST /api/demo/scenario` returns `400` in live mode — the **BREAK CI / FIX CI** buttons are only rendered when the server actually runs with `--demo` (a live page has no such buttons at all). Raw gateway errors live only in `GET /api/status` (`warnings`, `llm.note`); the rendered page never shows them. All GitHub text is HTML-escaped; URLs must be `http(s)`; a strict CSP (`default-src 'self'`) and `nosniff` are sent on every response.
- **Proof in the UI:** the **SPRITES CONNECTORS** block renders the same information as `sprite-env connectors list` (`github connected conn_…`, `openrouter connected conn_…`) plus the policy line *"deny-by-default · gateway injects credentials · the Sprite sends no Authorization header"*.

---

## Quick start (no keys, 10 seconds)

```bash
python3 server.py --demo            # http://localhost:8080  (demo data: red sweater)
# or:  python3 server.py --demo --scenario green
```

Then click around: **😈 BREAK CI (DEMO RED)** / **🎁 FIX CI (DEMO GREEN)** / **🔄 RUN THE ELF NOW** / **📋 COPY X POST**.
Useful CLI bits:

```bash
python3 server.py --demo --once --quiet              # one demo morning run -> state/snapshot.json
python3 server.py --demo --scenario green --dump-html out.html   # render the page with a snapshot
python3 server.py --show                             # print the saved snapshot JSON
python3 -m unittest discover -s tests -v             # 16 offline tests (mocked gateway)
```

## Run it live on a Fly.io Sprite

Full copy-paste guide: **[sprite-setup.md](sprite-setup.md)**. The short version:

```bash
# 1. a Sprite (Sprites 2) + this repo inside it
fly sprites create -o <org> ops-elf --skip-console
fly sprites exec -o <org> -s ops-elf -- git clone https://github.com/plomus-admin/ops-elf.git /home/sprite/ops-elf

# 2. in the Fly.io dashboard: Sprites → Connectors
#    connector: Custom API "github" (api.github.com + read-only PAT) → Access: Name Prefix "ops-elf", Allow all OFF
#    connector: OpenRouter (account API key / managed)              → Access: Name Prefix "ops-elf", Allow all OFF

# 3. check from inside the Sprite (same list as `sprite-env connectors list`)
fly sprites exec -o <org> -s ops-elf -- sprite-env connectors list

# 4. register the dashboard as the Sprite's `http` service on port 8080
fly sprites services register -o <org> -s ops-elf http --port 8080 --protocol http --restart always \
  --env OPS_ELF_REPOS=owner/repo1,owner/repo2 \
  -- python3 /home/sprite/ops-elf/server.py --port 8080

# 5. make the Sprite's URL public (that is the demo link you submit)
fly sprites config update -o <org> ops-elf --url-auth public
fly sprites url -o <org> ops-elf

# 6. wake it every morning at 07:00 KST (and put it back to sleep afterwards)
fly sprites automations create -o <org> ops-elf morning-elf \
  --cron '0 7 * * *' --timezone Asia/Seoul --exec --after sleep_if_woken --timeout 5m \
  -- /home/sprite/ops-elf/run_ops_elf.sh
fly sprites automations run -o <org> ops-elf morning-elf
```

Verify: `curl -s https://ops-elf-<orgcode>.sprites.app/api/status` → `"mode": "live"`, connector items `connected`, `"sweater": "red" | "green"`.

---

## Configuration (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `OPS_ELF_REPOS` | *(auto)* | Comma-separated `owner/repo` list to watch. If unset, the elf asks `GET /user/repos?sort=pushed` for the 3 most recently pushed repositories. |
| `OPS_ELF_MODEL` | `nvidia/nemotron-3.5-super-vl:free` | OpenRouter model id for the 3-line summary. The default is a $0 `:free` model — the BYOK key on this Sprite has no paid credits. |
| `OPS_ELF_MODEL_FALLBACKS` | `nvidia/nemotron-3.5-lightning:free,particle-ai/particle-1:free,openrouter/free` | Comma-separated free model ids tried in order when the primary answers an error (e.g. HTTP 429 on a shared free pool). Set to an empty string to disable fallbacks. |
| `OPS_ELF_MAX_RUNS_PER_REPO` | `3` | Failed runs shown per repo. |
| `OPS_ELF_MAX_ISSUES_PER_REPO` | `4` | Open issues shown per repo. |
| `OPS_ELF_DEMO_SCENARIO` | `red` | Demo mode scenario (`red` or `green`). |
| `OPS_ELF_MODE` | *(unset)* | Set to `demo` to force demo mode. |
| `OPS_ELF_HOST` / `OPS_ELF_PORT` (`PORT`) | `0.0.0.0` / `8080` | HTTP listen address. |
| `OPS_ELF_STATE_DIR` | `./state` | Where `snapshot.json` lives. |
| `OPS_ELF_GITHUB_GATEWAY` / `OPS_ELF_OPENROUTER_GATEWAY` | *(auto-discovered)* | Explicit gateway base URL overrides (e.g. `http://sprite.internal/v1/gateway/github/conn_xxx`). |
| `OPS_ELF_GATEWAY_LIST_URL` | *(auto)* | Override the `…/v1/gateway/list` URL (falls back to the Sprites 1 gateway URL on older Sprites). |

## HTTP API

| Method & path | What it returns |
|---|---|
| `GET /` | The sweater dashboard (server-rendered HTML with the current snapshot). |
| `GET /api/status` | `{ok, agent, version, mode, now_kst, sweater, verdict, totals, connectors, snapshot}` — everything the dashboard shows, as JSON. |
| `GET /api/healthz` | `{ok: true, mode}`. |
| `GET /api/share` | X-ready post text (≤ 280 chars, includes `@flydotio`). |
| `POST /api/run` | Run the elf now (collect → summarise → save). Live mode: 1 run / 20 s. |
| `POST /api/demo/scenario` | Demo mode only: `{"scenario": "red" | "green"}` — flips the mock data so the sweater changes colour. |

### Snapshot shape (`state/snapshot.json` — abbreviated)

```json
{
  "agent": "Ugly Sweater Ops Elf",
  "mode": "live",
  "generated_at": "2026-12-27T02:45:00Z",
  "generated_at_kst": "2026-12-27 11:45 KST",
  "hackmas": {"day": 2, "days_total": 7, "deadline_kst": "2027-01-02T17:00:00+09:00", "countdown": "D-6 TO SUBMIT"},
  "verdict": {"sweater": "red", "label": "NAUGHTY CI", "headline": "3 failed CI runs across 2 of 3 repos", "subline": "…"},
  "totals": {"repos": 3, "repos_failing": 2, "failed_runs": 3, "open_issues": 4},
  "repos": [{"full_name": "owner/repo", "failed_runs": [{"workflow": "…", "run_number": 412, "branch": "main", "age": "2h ago", "url": "…"}], "open_issues": [{"number": 37, "title": "…", "labels": ["bug"], "age": "3d ago", "url": "…"}]}],
  "summary": {"lines": ["…", "…", "…"], "wisdom": "…", "source": "openrouter · nvidia/nemotron-3.5-super-vl:free"},
  "connectors": {"source": "gateway-list (http://sprite.internal/v1/gateway/list)", "items": [{"provider": "github", "status": "connected", "connection_id": "conn_…"}]},
  "warnings": []
}
```

## How the 3-line summary is made

- Prompt (`ELF_SYSTEM_PROMPT` in `server.py`) asks OpenRouter for **JSON only**: `{"lines": [3 strings ≤ ~110 chars], "wisdom": "one line"}` — line 1 = most urgent failed CI run, line 2 = oldest open issue, line 3 = one concrete action for today. Ages and repo names are computed in Python and passed in the digest, so the model never has to guess dates.
- Only **$0 `:free` models** are called: `OPS_ELF_MODEL` (default `nvidia/nemotron-3.5-super-vl:free`) first, then the `OPS_ELF_MODEL_FALLBACKS` list (`nvidia/nemotron-3.5-lightning:free`, `particle-ai/particle-1:free`, `openrouter/free`) when a shared free pool answers HTTP 429. The request sends `"reasoning": {"enabled": false}` so reasoning models do not spend the whole token budget on hidden thinking and return empty `content`. The `openrouter` connector is a BYOK API-key connector, reported as `"auth_style": "byok"`.
- The response is validated (3 strings + wisdom); anything missing is filled from the **offline rule-based summary** (`offline_summary()`), which is also the whole fallback when the OpenRouter connector is missing or denied. The snapshot always says which source produced the text (`summary.source`: `openrouter · <model>` or `elf-offline-fallback (rules, no LLM)`).

## Project layout

```
ugly-sweater-ops-elf/
├── server.py            # the whole agent + HTTP server + renderer (stdlib only)
├── public/index.html    # single-file sweater dashboard (zero external deps)
├── run_ops_elf.sh       # morning job (07:00 KST) → server.py --once
├── cron.example         # Sprites automation / HTTP API / crontab
├── sprite-setup.md      # step-by-step deploy guide (Korean, commands verbatim)
├── Dockerfile           # optional container build
├── README.md            # this file
├── SUBMISSION_DRAFT.md  # Hack-mas submission copy, X/Bluesky drafts, 40s demo script
├── preview_red.png      # real screenshot: NAUGHTY CI (red sweater)
├── preview_green.png    # real screenshot: NICE CI (green sweater)
├── tests/test_elf.py    # 16 offline tests (python3 -m unittest discover -s tests -v)
└── state/               # runtime: snapshot.json, cron.log (git-ignored)
```

## Hack-mas 2026 requirement checklist

- [x] **Built during Hack-mas** (Dec 26, 2026 – Jan 1, 2027) — started 2026-12-27 KST.
- [x] **An agent that runs on a Fly.io Sprite** — Sprite 2 `ops-elf`, `http` service on :8080, 07:00 KST automation.
- [x] **Uses at least one Sprites connector** — two: `github` (Sprites Custom API connector with a read-only PAT — Actions runs + issues) and `openrouter` (Sprites API-key connector — 3-line summary + elf wisdom, with a rules-based fallback if the LLM is unavailable). Both called via `http://sprite.internal/v1/gateway/<provider>/<connection_id>/<path>` with no `Authorization` header.
- [x] **Share on X / Bluesky / LinkedIn / Reddit tagging `@flydotio`** — posted on X on 2027-01-01: https://x.com/plomus_official/status/2138803564759986662 (main post tagging `@flydotio` + live dashboard screenshots, with follow-up replies carrying the code link and `/api/status` proof). Drafts + 40 s video script in [SUBMISSION_DRAFT.md](SUBMISSION_DRAFT.md); the dashboard's **📋 COPY X POST** button copies an up-to-date post.
- [x] **Link to code + link to demo + 1–2 sentence description** — see the table at the top and SUBMISSION_DRAFT.md.
- [x] **Fly.io rules followed** — developers everywhere are welcome and multiple projects are allowed (FAQ: "Can I submit more than one project? Yes. You can submit multiple projects to Hack-mas. Send a separate submission for each one.").

## Credits

Made by PLoMUS for Fly.io Hack-mas 2026. No warranty; knit responsibly. 🎄
