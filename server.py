#!/usr/bin/env python3
"""
Ugly Sweater Ops Elf
====================
A personal agent that runs on a Fly.io Sprite. Every morning it wakes up, reads
your GitHub failed CI runs + open issues through the Sprites connector gateway
(a `github` connector), asks OpenRouter (an `openrouter` connector) for a
3-line breakfast summary, and hangs the result on a gloriously tacky knitted
sweater web dashboard:

    red sweater   -> at least one failed CI run ("NAUGHTY CI")
    green sweater -> zero failed runs ("NICE CI")

Zero third-party dependencies: Python 3.11+ standard library only.

Connector rules honoured here:
  * The Sprite NEVER holds a GitHub or OpenRouter token.
  * Requests go to the Sprites gateway (http://sprite.internal/v1/gateway/...)
    with NO Authorization header; the gateway authenticates the Sprite and
    injects the stored credential.
  * Connector access is deny-by-default: an unconfigured / unapproved sprite
    simply gets 401/403 from the gateway, which this app reports honestly.

Modes
-----
  --demo    Built-in mock data (red / green scenarios). No network, no keys.
  (live)    Sprites 2 Sprite with `github` + `openrouter` connectors.

CLI
---
  python3 server.py --demo                 # serve the demo dashboard
  python3 server.py --demo --scenario green
  python3 server.py --once [--demo]        # one morning run (cron / automation)
  python3 server.py --dump-html out.html   # render the page with current data
  python3 server.py --show                 # print the saved snapshot JSON
  python3 server.py --port 8080            # live mode on a Sprite (default)

Environment
-----------
  OPS_ELF_REPOS              "owner/repo,owner/repo2"  (comma separated; if unset
                             the elf auto-picks the 3 most recently pushed repos
                             from GET /user/repos)
  OPS_ELF_MODEL              OpenRouter model id (default: openrouter/auto)
  OPS_ELF_MAX_RUNS_PER_REPO  default 3
  OPS_ELF_MAX_ISSUES_PER_REPO default 4
  OPS_ELF_DEMO_SCENARIO      red | green (demo mode default: red)
  OPS_ELF_MODE               set to "demo" to force demo mode
  OPS_ELF_PORT / PORT        default 8080
  OPS_ELF_HOST               default 0.0.0.0
  OPS_ELF_STATE_DIR          default ./state
  OPS_ELF_GITHUB_GATEWAY     optional explicit gateway base URL override
  OPS_ELF_OPENROUTER_GATEWAY optional explicit gateway base URL override
  OPS_ELF_GATEWAY_LIST_URL   optional explicit gateway list URL override
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
PUBLIC_DIR = ROOT / "public"
INDEX_PATH = PUBLIC_DIR / "index.html"

KST = ZoneInfo("Asia/Seoul")
PST = ZoneInfo("America/Los_Angeles")
UTC = timezone.utc

AGENT_NAME = "Ugly Sweater Ops Elf"
VERSION = "1.0.0"

# Hack-mas 2026: Saturday December 26, 2026 -> Friday January 1, 2027 (7 days)
HACKMAS_FIRST_DAY = date(2026, 12, 26)
HACKMAS_LAST_DAY = date(2027, 1, 1)
HACKMAS_DAYS = 7
# "before midnight PST on Friday, January 1" -> 2027-01-02 00:00 PST == 2027-01-02 17:00 KST
SUBMIT_DEADLINE_PST = datetime(2027, 1, 2, 0, 0, 0, tzinfo=PST)
SUBMIT_DEADLINE_KST = SUBMIT_DEADLINE_PST.astimezone(KST)

# Free OpenRouter models only: the BYOK key stored in the openrouter connector has no
# paid credits, so anything billed returns HTTP 402. OPS_ELF_MODEL is tried first; the
# rest are $0 `:free` fallbacks used when a model is rate-limited upstream or retired.
DEFAULT_MODEL = "nvidia/nemotron-3.5-super-vl:free"
DEFAULT_FALLBACK_MODELS = [
    "nvidia/nemotron-3.5-lightning:free",
    "particle-ai/particle-1:free",
    "openrouter/free",
]

# Sprites 2 gateway list (returns the same list as `sprite-env connectors list`)
GATEWAY_LIST_URLS = [
    "http://sprite.internal/v1/gateway/list",
    "https://api.sprites.dev/v1/gateway/list",  # Sprites 1 legacy gateway
]

RUNTIME = {"mode": "live", "scenario": None}
STATE_LOCK = threading.Lock()
LAST_LIVE_RUN = {"ts": 0.0}
LIVE_RUN_MIN_INTERVAL_S = 20.0


# --------------------------------------------------------------------------- #
# Small config / time helpers
# --------------------------------------------------------------------------- #

def state_dir() -> Path:
    return Path(os.environ.get("OPS_ELF_STATE_DIR", str(ROOT / "state")))


def snapshot_path() -> Path:
    return state_dir() / "snapshot.json"


def env_int(name: str, default: int) -> int:
    try:
        return max(1, int(os.environ.get(name, str(default))))
    except ValueError:
        return default


def now_utc() -> datetime:
    return datetime.now(UTC)


def iso_z(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def fmt_kst(dt: datetime) -> str:
    return dt.astimezone(KST).strftime("%Y-%m-%d %H:%M KST")


def fmt_kst_short(ts: str) -> str:
    dt = parse_iso(ts)
    if not dt:
        return "—"
    return fmt_kst(dt)


def parse_iso(ts) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return None


def age_label(ts, now: datetime | None = None) -> str:
    dt = parse_iso(ts)
    if not dt:
        return "a while ago"
    now = now or now_utc()
    secs = max(0, int((now - dt).total_seconds()))
    if secs < 90:
        return "just now"
    mins = secs // 60
    if mins < 60:
        return f"{mins}m ago"
    hrs = mins // 60
    if hrs < 48:
        return f"{hrs}h ago"
    return f"{hrs // 24}d ago"


def hackmas_day(dt: datetime | None = None) -> int:
    d = (dt or now_utc()).astimezone(KST).date()
    return max(1, min(HACKMAS_DAYS, (d - HACKMAS_FIRST_DAY).days + 1))


def countdown_label(dt: datetime | None = None) -> str:
    now = dt or now_utc()
    secs = int((SUBMIT_DEADLINE_KST - now).total_seconds())
    if secs <= 0:
        return "SUBMISSIONS CLOSED"
    days = secs // 86400
    hours = (secs % 86400) // 3600
    if days >= 1:
        return f"D-{days} TO SUBMIT"
    return f"{max(1, hours)}H TO SUBMIT"


# --------------------------------------------------------------------------- #
# Gateway HTTP helpers (stdlib only, never sends Authorization)
# --------------------------------------------------------------------------- #

class GatewayError(Exception):
    pass


def http_json(url: str, method: str = "GET", payload=None, timeout: float = 25.0):
    """Call a Sprites gateway URL (or GitHub/OpenRouter through it) and parse JSON.

    No Authorization header is ever attached: on a Sprite the gateway
    authenticates the caller by the Sprite's identity and injects the stored
    connector credential itself.
    """
    headers = {
        "Accept": "application/json",
        "User-Agent": f"ugly-sweater-ops-elf/{VERSION}",
    }
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
            return resp.status, (json.loads(raw) if raw.strip() else None)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:400]
        hint = ""
        if exc.code in (401, 403):
            hint = " (connector denied: check the connector's access policy / name prefix 'ops-elf', or its endpoint allow-list)"
        raise GatewayError(f"HTTP {exc.code} from {url}{hint}: {body}") from None
    except Exception as exc:  # URLError, timeout, connection refused, bad JSON
        raise GatewayError(f"request failed for {url}: {exc}") from None


# --------------------------------------------------------------------------- #
# Connector discovery (`sprite-env connectors list` equivalent)
# --------------------------------------------------------------------------- #

def _as_conn_entries(block) -> list[dict]:
    """Normalise whatever shape the gateway list returns into a list of dicts."""
    out: list[dict] = []
    if block is None:
        return out
    if isinstance(block, list):
        for item in block:
            if isinstance(item, dict):
                out.append(item)
            elif isinstance(item, str):
                out.append({"provider": item})
        return out
    if isinstance(block, dict):
        for key in ("connections", "connected", "items"):
            if key in block and isinstance(block[key], (list, dict)):
                nested = _as_conn_entries(block[key])
                if nested:
                    return nested
        # dict keyed by provider name -> details
        if any(isinstance(v, dict) for v in block.values()):
            for key, val in block.items():
                if isinstance(val, dict):
                    entry = dict(val)
                    entry.setdefault("provider", key)
                    out.append(entry)
        return out
    return out


def _normalize_conn(entry: dict) -> dict:
    provider = str(
        entry.get("provider")
        or entry.get("name")
        or entry.get("connector")
        or entry.get("type")
        or ""
    ).strip().lower()
    cid = str(
        entry.get("id")
        or entry.get("connection_id")
        or entry.get("connector_id")
        or ""
    )
    gbu = str(
        entry.get("gateway_base_url")
        or entry.get("gateway_url")
        or entry.get("gateway")
        or ""
    )
    raw_style = str(
        entry.get("auth_style")
        or entry.get("credential_style")
        or entry.get("auth_type")
        or entry.get("credential_type")
        or entry.get("connection_type")  # what the Sprites gateway list actually returns
        or ""
    ).strip().lower()
    # The gateway says `connection_type: "api_key"` for a connector that holds the
    # user's own key (BYOK) — report that as `byok`, not as a Sprites-billed `managed`.
    style = {"api_key": "byok", "oauth": "oauth", "custom_api": "custom-api"}.get(raw_style, raw_style)
    return {"provider": provider, "connection_id": cid, "gateway_base_url": gbu, "auth_style": style}


def _promote_custom_api(entries: list[dict]) -> list[dict]:
    """Expose a Sprites `custom_api` connector as the provider it fronts.

    Sprites lists every Custom API connector under provider `custom_api`, with the
    connector's name in provider_account_id / display_name and the upstream host in
    base_api_url. A connector named `github` (or pointing at api.github.com) is
    treated as the `github` provider here so the elf can call it the same way as a
    first-class connector; auth_style is marked "custom-api" so the dashboard says
    how it is wired (BYOK token held by the gateway, never on the Sprite).
    """
    out = []
    for entry in entries or []:
        if not isinstance(entry, dict) or str(entry.get("provider") or "").lower() != "custom_api":
            out.append(entry)
            continue
        ident = " ".join(
            str(entry.get(k) or "")
            for k in ("provider_account_id", "provider_account_name", "display_name", "name", "description")
        ).lower()
        base = str(entry.get("base_api_url") or entry.get("upstream_host") or "").lower()
        target = None
        if "github" in ident or "api.github.com" in base:
            target = "github"
        elif "openrouter" in ident or "openrouter.ai" in base:
            target = "openrouter"
        if target:
            promoted = dict(entry)
            promoted["provider"] = target
            promoted["auth_style"] = "custom-api"
            out.append(promoted)
        else:
            out.append(entry)
    return out


def discover_connectors() -> dict:
    """Find which Sprites connectors this Sprite may use.

    Order: HTTP gateway list (Sprites 2 -> Sprites 1) -> `sprite-env connectors list`
    -> `sprite-env connectors find <provider>` -> env overrides.
    """
    info = {"source": None, "connections": [], "restricted": [], "available": [], "raw_text": "", "errors": []}

    urls = []
    override = os.environ.get("OPS_ELF_GATEWAY_LIST_URL")
    if override:
        urls.append(override)
    urls.extend(GATEWAY_LIST_URLS)

    for url in urls:
        try:
            _, data = http_json(url, timeout=6)
        except GatewayError as exc:
            info["errors"].append(str(exc)[:200])
            continue
        if isinstance(data, dict):
            info["source"] = f"gateway-list ({url})"
            info["connections"] = [_normalize_conn(e) for e in _promote_custom_api(_as_conn_entries(data.get("connections")))]
            info["restricted"] = [_normalize_conn(e) for e in _promote_custom_api(_as_conn_entries(data.get("restricted")))]
            info["available"] = [_normalize_conn(e) for e in _as_conn_entries(data.get("available"))]
            return _apply_gateway_env(info)

    exe = shutil.which("sprite-env")
    if exe:
        try:
            proc = subprocess.run([exe, "connectors", "list"], capture_output=True, text=True, timeout=20)
            text = (proc.stdout or "").strip()
            if proc.returncode == 0 and text:
                info["raw_text"] = text[:4000]
                try:
                    data = json.loads(text)
                except json.JSONDecodeError:
                    data = None
                if isinstance(data, (dict, list)):
                    block = data if isinstance(data, dict) else {"connections": data}
                    info["source"] = "sprite-env connectors list"
                    info["connections"] = [_normalize_conn(e) for e in _promote_custom_api(_as_conn_entries(block.get("connections") or block))]
                    info["restricted"] = [_normalize_conn(e) for e in _promote_custom_api(_as_conn_entries(block.get("restricted")))]
                    info["available"] = [_normalize_conn(e) for e in _as_conn_entries(block.get("available"))]
                    if info["connections"] or info["restricted"]:
                        return _apply_gateway_env(info)
        except Exception as exc:  # noqa: BLE001
            info["errors"].append(f"sprite-env connectors list: {exc}"[:200])

        for prov in ("github", "openrouter"):
            try:
                proc = subprocess.run([exe, "connectors", "find", prov], capture_output=True, text=True, timeout=20)
                out = (proc.stdout or "").strip()
                if not out.startswith("{"):
                    continue
                doc = json.loads(out)
            except Exception:  # noqa: BLE001
                continue
            match = doc.get("match")
            conn = doc.get("connector") or {}
            if match == "connected":
                entry = _normalize_conn({**conn, "provider": conn.get("provider") or prov})
                entry["provider"] = prov
                info["connections"].append(entry)
                info["source"] = info["source"] or "sprite-env connectors find"
            elif match == "restricted":
                info["restricted"].append(_normalize_conn({**conn, "provider": prov}))
                info["source"] = info["source"] or "sprite-env connectors find"
    return _apply_gateway_env(info)


def _apply_gateway_env(info: dict) -> dict:
    """Allow explicit gateway base URL overrides via environment."""
    overrides = {
        "github": os.environ.get("OPS_ELF_GITHUB_GATEWAY", "").strip(),
        "openrouter": os.environ.get("OPS_ELF_OPENROUTER_GATEWAY", "").strip(),
    }
    for prov, base in overrides.items():
        if not base:
            continue
        existing = next((c for c in info["connections"] if c.get("provider") == prov), None)
        if existing is not None:
            existing["gateway_base_url"] = base
            existing["connection_id"] = existing.get("connection_id") or base.rstrip("/").split("/")[-1]
        else:
            info["connections"].append({
                "provider": prov,
                "connection_id": base.rstrip("/").split("/")[-1],
                "gateway_base_url": base.rstrip("/"),
                "auth_style": "env-override",
            })
        if not info["source"]:
            info["source"] = "env gateway override"
    return info


def pick_connection(conns: list[dict], provider: str) -> dict | None:
    for conn in conns or []:
        if (conn.get("provider") or "") == provider and conn.get("gateway_base_url"):
            return conn
    return None


# --------------------------------------------------------------------------- #
# GitHub collection (through the github connector gateway)
# --------------------------------------------------------------------------- #

def parse_repo_list(value: str) -> list[str]:
    repos = []
    for part in re.split(r"[,\s]+", value or ""):
        part = part.strip().strip("/")
        if not part:
            continue
        if "/" not in part:
            continue
        owner, name = part.split("/", 1)
        if owner and name:
            repos.append(f"{owner}/{name}")
    return repos


def _gh_get(gateway_base: str, path: str, timeout: float = 25.0):
    return http_json(gateway_base.rstrip("/") + path, timeout=timeout)


def gh_collect(github_base: str, warnings: list[str], now: datetime) -> list[dict]:
    max_runs = env_int("OPS_ELF_MAX_RUNS_PER_REPO", 3)
    max_issues = env_int("OPS_ELF_MAX_ISSUES_PER_REPO", 4)

    names = parse_repo_list(os.environ.get("OPS_ELF_REPOS", ""))
    if not names:
        try:
            _, data = _gh_get(
                github_base,
                "/user/repos?sort=pushed&direction=desc&per_page=3&affiliation=owner,collaborator,organization_member",
            )
        except GatewayError as exc:
            raise GatewayError(
                "OPS_ELF_REPOS is not set and GET /user/repos failed through the github connector: " + str(exc)
            ) from None
        rows = data if isinstance(data, list) else []
        names = [str(r.get("full_name")) for r in rows if isinstance(r, dict) and r.get("full_name")][:3]
        if not names:
            raise GatewayError("OPS_ELF_REPOS is empty and /user/repos returned no repositories.")
        warnings.append("OPS_ELF_REPOS was not set — auto-picked the 3 most recently pushed repos.")

    repos: list[dict] = []
    for full in names[:8]:
        owner, name = full.split("/", 1)
        repo = {
            "full_name": full,
            "owner": owner,
            "name": name,
            "repo_url": f"https://github.com/{full}",
            "failed_runs": [],
            "open_issues": [],
            "error": None,
        }
        try:
            _, runs_doc = _gh_get(github_base, f"/repos/{full}/actions/runs?status=failure&per_page={max_runs}")
            runs = (runs_doc or {}).get("workflow_runs") if isinstance(runs_doc, dict) else None
            for run in (runs or [])[:max_runs]:
                if not isinstance(run, dict):
                    continue
                updated = run.get("updated_at") or run.get("created_at") or ""
                repo["failed_runs"].append({
                    "id": run.get("id"),
                    "workflow": run.get("name") or "workflow",
                    "title": run.get("display_title") or run.get("name") or "",
                    "run_number": run.get("run_number"),
                    "branch": run.get("head_branch") or "?",
                    "event": run.get("event") or "",
                    "url": run.get("html_url") or f"https://github.com/{full}/actions",
                    "updated_at": updated,
                    "updated_at_kst": fmt_kst(parse_iso(updated)) if parse_iso(updated) else "—",
                    "age": age_label(updated, now),
                })
        except GatewayError as exc:
            repo["error"] = str(exc)[:300]
            warnings.append(f"{full} actions: {str(exc)[:200]}")

        try:
            _, issues_doc = _gh_get(
                github_base,
                f"/repos/{full}/issues?state=open&per_page={max_issues + 5}&sort=updated&direction=desc",
            )
            count = 0
            for issue in (issues_doc if isinstance(issues_doc, list) else []):
                if not isinstance(issue, dict) or "pull_request" in issue:
                    continue
                updated = issue.get("updated_at") or issue.get("created_at") or ""
                created = issue.get("created_at") or ""
                repo["open_issues"].append({
                    "number": issue.get("number"),
                    "title": issue.get("title") or "",
                    "url": issue.get("html_url") or f"https://github.com/{full}/issues",
                    "labels": [l.get("name") for l in (issue.get("labels") or []) if isinstance(l, dict) and l.get("name")],
                    "comments": issue.get("comments") or 0,
                    "author": ((issue.get("user") or {}).get("login")) or "",
                    "created_at": created,
                    "updated_at": updated,
                    "age": age_label(updated or created, now),
                    "quiet_for": age_label(created, now),
                })
                count += 1
                if count >= max_issues:
                    break
        except GatewayError as exc:
            repo["error"] = ((repo["error"] + "; ") if repo["error"] else "") + str(exc)[:300]
            warnings.append(f"{full} issues: {str(exc)[:200]}")

        repos.append(repo)
    return repos


# --------------------------------------------------------------------------- #
# OpenRouter summary (through the openrouter connector gateway)
# --------------------------------------------------------------------------- #

ELF_SYSTEM_PROMPT = """You are the Ugly Sweater Ops Elf: a tiny, cheerful, slightly passive-aggressive Christmas elf who reads a developer's GitHub overnight and reports at breakfast.

You receive JSON describing the developer's repos: failed CI runs (workflow, title, branch, run number, age) and open issues (number, title, labels, age). Produce the text that will be knitted onto today's sweater dashboard.

Return ONLY a JSON object, no markdown, exactly this shape:
{"lines": ["...", "...", "..."], "wisdom": "..."}

Rules:
- "lines" is EXACTLY 3 strings, plain English, max ~110 characters each, no emoji, no hashtags, no markdown.
  - line 1: the most urgent failed CI run (repo + workflow + why it matters), or a warm celebration if there are none.
  - line 2: the oldest / most ignored open issue ("oldest wish"), or note that the wishlist is empty.
  - line 3: one concrete, small action the developer can do today.
- "wisdom": one punchy festive one-liner (max 110 characters) in the voice of a cheerfully passive-aggressive elf about shipping or the state of the repos today. No emoji.
- Be accurate: only mention repos, workflows, issue numbers and ages that appear in the JSON. Never invent numbers."""


def openrouter_chat_url(gateway_base: str) -> str:
    base = gateway_base.rstrip("/")
    if base.endswith("/v1"):
        return base + "/chat/completions"
    return base + "/v1/chat/completions"


def build_digest(repos: list[dict], now: datetime) -> dict:
    return {
        "date_kst": now.astimezone(KST).strftime("%Y-%m-%d %A"),
        "day_of_hackmas": hackmas_day(now),
        "repos": [
            {
                "repo": r["full_name"],
                "failed_runs": [
                    {
                        "workflow": x.get("workflow"),
                        "title": x.get("title"),
                        "branch": x.get("branch"),
                        "run_number": x.get("run_number"),
                        "age": x.get("age"),
                    }
                    for x in r.get("failed_runs", [])
                ],
                "open_issues": [
                    {
                        "number": x.get("number"),
                        "title": x.get("title"),
                        "labels": x.get("labels", []),
                        "age": x.get("age"),
                        "comments": x.get("comments", 0),
                    }
                    for x in r.get("open_issues", [])
                ],
            }
            for r in repos
        ],
    }


def _extract_llm_json(content) -> dict | None:
    if isinstance(content, list):
        content = "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in content)
    content = str(content or "").strip()
    if content.startswith("```"):
        content = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", content).strip()
    match = re.search(r"\{.*\}", content, re.S)
    if not match:
        return None
    try:
        doc = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    return doc if isinstance(doc, dict) else None


def model_candidates() -> list[str]:
    """OpenRouter model ids to try in order: OPS_ELF_MODEL first, then free fallbacks.

    OPS_ELF_MODEL_FALLBACKS overrides the fallback list (comma separated; set it to an
    empty string to disable fallbacks).
    """
    primary = (os.environ.get("OPS_ELF_MODEL") or "").strip() or DEFAULT_MODEL
    raw = os.environ.get("OPS_ELF_MODEL_FALLBACKS")
    if raw is None:
        raw = ",".join(DEFAULT_FALLBACK_MODELS)
    out: list[str] = []
    for name in [primary] + [p.strip() for p in raw.split(",")]:
        if name and name not in out:
            out.append(name)
    return out


def llm_summarize(gateway_base: str, model: str, digest: dict, warnings: list[str], now: datetime) -> dict:
    url = openrouter_chat_url(gateway_base)
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": ELF_SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(digest, ensure_ascii=False)},
        ],
        "temperature": 0.7,
        "max_tokens": 600,
        # Free models are often reasoning models: without this they spend the whole
        # token budget thinking and return an empty `content`.
        "reasoning": {"enabled": False},
    }
    _, data = http_json(url, method="POST", payload=payload, timeout=60)
    if not isinstance(data, dict):
        raise GatewayError("openrouter connector returned a non-JSON body")
    choices = data.get("choices") or []
    message = (choices[0].get("message") or {}) if choices and isinstance(choices[0], dict) else {}
    doc = _extract_llm_json(message.get("content"))
    usage = data.get("usage") or {}
    cost = usage.get("cost") if isinstance(usage, dict) else None
    used_model = data.get("model") or model

    lines: list[str] = []
    wisdom = ""
    if doc:
        raw_lines = doc.get("lines")
        if isinstance(raw_lines, str):
            raw_lines = [raw_lines]
        if isinstance(raw_lines, list):
            lines = [str(x).strip() for x in raw_lines if str(x).strip()][:3]
        wisdom = str(doc.get("wisdom") or "").strip()
    if len(lines) < 3 or not wisdom:
        # Model returned something odd — keep what we got and fill the rest locally.
        fb_lines, fb_wisdom = offline_summary(digest, now)
        while len(lines) < 3:
            lines.append(fb_lines[len(lines)])
        wisdom = wisdom or fb_wisdom
        warnings.append("openrouter returned an unexpected shape — partially filled by the elf's offline rules.")

    summary = {
        "lines": lines,
        "wisdom": wisdom[:180],
        "source": f"openrouter · {used_model}",
        "model": used_model,
    }
    if isinstance(cost, (int, float)):
        summary["cost_usd"] = round(float(cost), 6)
    return summary


# --------------------------------------------------------------------------- #
# Offline rule-based summary (fallback when the LLM connector is unavailable)
# --------------------------------------------------------------------------- #

WISDOM_POOL_RED = [
    "Santa checks his CI twice; your pipeline only gets one deploy. Fix the red one first.",
    "A red sweater is only fashionable if the build turns green before lunch.",
    "The elves don't fear the bug. They fear the developer who saw the red X and went back to sleep.",
    "Nothing says Christmas morning like a failed workflow and 47 unread issue emails.",
    "Cocoa first, then the failing job. The elves are flexible, the deadline is not.",
]
WISDOM_POOL_GREEN = [
    "A green pipeline is just a red one that hasn't met a deadline yet. Enjoy it while the loom hums.",
    "All green? Suspicious. Check the issue tracker before the cocoa goes cold.",
    "The best present you can give your future self is a passing deploy on a Friday.",
    "Green sweater, clear conscience, zero failed runs. The elves approve of this commit.",
    "Ship while the lights are green — the naughty list is always hiring.",
]


def offline_summary(digest: dict, now: datetime | None = None):
    """Build a deterministic 3-line summary + elf wisdom straight from the data."""
    now = now or now_utc()
    repos = digest.get("repos") or []
    total_repos = len(repos)
    failed = sum(len(r.get("failed_runs") or []) for r in repos)
    issues = []
    for r in repos:
        for it in r.get("open_issues") or []:
            issues.append({**it, "repo": r.get("repo")})
    issues.sort(key=lambda i: str(i.get("age") or ""))

    lines: list[str] = []
    if failed:
        top_repo, top_run = None, None
        for r in repos:
            for run in r.get("failed_runs") or []:
                if top_run is None or str(run.get("age") or "") < str(top_run.get("age") or ""):
                    top_repo, top_run = r, run
        lines.append(
            f"{top_repo['repo']} · “{top_run.get('workflow')}” is red (run #{top_run.get('run_number')}, "
            f"{top_run.get('branch')}, {top_run.get('age')})."
        )
        failing_repos = [r["repo"] for r in repos if r.get("failed_runs")]
        if len(failing_repos) > 1 or failed > 1:
            lines[0] += f" {failed} failed run{'s' if failed != 1 else ''} on {len(failing_repos)} repo{'s' if len(failing_repos) != 1 else ''}."
    else:
        lines.append(
            f"All {total_repos} repo{'s' if total_repos != 1 else ''} green — 0 failed CI runs this morning. The sweater stays pine green."
        )

    if issues:
        oldest = issues[0]
        lines.append(
            f"Oldest wish: {oldest['repo']} #{oldest.get('number')} “{oldest.get('title')}” ({oldest.get('age')})."
        )
    else:
        lines.append("No open issues — the elves have nothing to gossip about (suspicious).")

    if failed:
        lines.append(
            f"Today: open the failing workflow, press “Re-run failed jobs”, then skim {len(issues)} open issue{'s' if len(issues) != 1 else ''} before cocoa."
        )
    else:
        lines.append(
            f"Today: cut a release while it's quiet and close one of the {len(issues)} open wishlist item{'s' if len(issues) != 1 else ''}."
        )

    pool = WISDOM_POOL_RED if failed else WISDOM_POOL_GREEN
    wisdom = pool[(hackmas_day(now) + len(issues)) % len(pool)]
    return lines, wisdom


# --------------------------------------------------------------------------- #
# Demo data (no network, no keys — for local previews and judges)
# --------------------------------------------------------------------------- #

def _demo_repo(full: str, failed: list[dict], issues: list[dict]) -> dict:
    owner, name = full.split("/", 1)
    return {
        "full_name": full,
        "owner": owner,
        "name": name,
        "repo_url": "",
        "failed_runs": failed,
        "open_issues": issues,
        "error": None,
    }


def _demo_run(workflow: str, title: str, number: int, branch: str, hours_ago: float, now: datetime) -> dict:
    ts = iso_z(now - timedelta(hours=hours_ago))
    return {
        "id": number, "workflow": workflow, "title": title, "run_number": number, "branch": branch,
        "event": "push", "url": "", "updated_at": ts, "updated_at_kst": fmt_kst(parse_iso(ts)),
        "age": age_label(ts, now),
    }


def _demo_issue(number: int, title: str, labels: list[str], comments: int, hours_ago: float, now: datetime) -> dict:
    ts = iso_z(now - timedelta(hours=hours_ago))
    return {
        "number": number, "title": title, "url": "", "labels": labels, "comments": comments,
        "author": "elf-ops", "created_at": ts, "updated_at": ts, "age": age_label(ts, now),
        "quiet_for": age_label(ts, now),
    }


def demo_repos(scenario: str, now: datetime) -> list[dict]:
    common_issues = [
        _demo_issue(12, "Add alarm when carrot inventory runs low", ["enhancement"], 1, 96, now),
        _demo_issue(5, "Document the /coal endpoint", ["docs"], 0, 144, now),
    ]
    if scenario == "green":
        return [
            _demo_repo("acme-inc/present-sorter", [], [
                _demo_issue(39, "Add a bow to the empty-cart illustration", ["good first issue"], 2, 12, now),
            ]),
            _demo_repo("acme-inc/sleigh-telemetry", [], [common_issues[0]]),
            _demo_repo("acme-inc/naughty-list-api", [], [common_issues[1]]),
        ]
    return [
        _demo_repo("acme-inc/present-sorter", [
            _demo_run("Deploy Nice List to Production", "Fix gift-wrap rounding on mobile", 412, "main", 2.1, now),
            _demo_run("Nightly Elf Lint", "chore: trim trailing coal", 409, "main", 14, now),
        ], [
            _demo_issue(37, "Snowflake SVG overflows the sweater on 360px screens", ["bug", "ui"], 3, 72, now),
            _demo_issue(34, "Wishlist API returns 429 on Christmas Eve", ["bug", "api"], 5, 26, now),
        ]),
        _demo_repo("acme-inc/sleigh-telemetry", [
            _demo_run("Unit Tests", "test_rudolph_nose_blinks", 88, "feature/blink", 5, now),
        ], [common_issues[0]]),
        _demo_repo("acme-inc/naughty-list-api", [], [common_issues[1]]),
    ]


def demo_summary(scenario: str) -> dict:
    if scenario == "green":
        return {
            "lines": [
                "All 3 repos are green — 0 failed CI runs and the sleigh left the garage on time.",
                "Oldest wish: naughty-list-api #5 “Document the /coal endpoint” has waited 6d for some love.",
                "Today: cut a release while it's quiet and close one small issue before the cocoa gets cold.",
            ],
            "wisdom": "A green pipeline is just a red one that hasn't met a deadline yet. Enjoy it while the loom hums.",
            "source": "demo-mock · pretend-LLM",
        }
    return {
        "lines": [
            "present-sorter · “Deploy Nice List to Production” is red (run #412, main, 2h ago) — gift-wrap rounding on mobile.",
            "Oldest wish: naughty-list-api #5 “Document the /coal endpoint” (6d) — plus 3 more open issues on the wire.",
            "Today: re-run “Nightly Elf Lint”, then fix the 360px snowflake overflow (#37) and ship before lunch.",
        ],
        "wisdom": "Santa checks his CI twice — your pipeline only gets one deploy. Fix the red one, then hang the lights.",
        "source": "demo-mock · pretend-LLM",
    }


def demo_connectors() -> dict:
    return {
        "source": "sprite-env connectors list (demo fixture)",
        "connections": [
            {"provider": "github", "connection_id": "conn_gh_demo7f3a91", "gateway_base_url": "http://sprite.internal/v1/gateway/github/conn_gh_demo7f3a91", "auth_style": "oauth"},
            {"provider": "openrouter", "connection_id": "conn_or_demo05b2ce", "gateway_base_url": "http://sprite.internal/v1/gateway/openrouter/conn_or_demo05b2ce", "auth_style": "managed"},
        ],
        "restricted": [],
        "available": [],
        "raw_text": "",
        "errors": [],
    }


# --------------------------------------------------------------------------- #
# Snapshot assembly
# --------------------------------------------------------------------------- #

def flatten_issues(repos: list[dict]) -> list[dict]:
    out = []
    for repo in repos:
        for issue in repo.get("open_issues") or []:
            item = dict(issue)
            item["repo"] = repo["full_name"]
            out.append(item)
    out.sort(key=lambda i: str(i.get("updated_at") or ""))  # oldest (most ignored) first
    return out


def build_connector_view(info: dict, mode: str, model: str | None = None) -> dict:
    conns = info.get("connections") or []
    restricted = info.get("restricted") or []
    items = []
    specs = [
        ("github", "OAuth · read Actions runs + issues"),
        ("openrouter", ("LLM · " + (model or DEFAULT_MODEL)) if model else "LLM · 3-line summary + elf wisdom"),
    ]
    for provider, note in specs:
        conn = next((c for c in conns if (c.get("provider") or "") == provider and c.get("gateway_base_url")), None)
        if conn:
            style = conn.get("auth_style") or ("oauth" if provider == "github" else "managed")
            if provider == "github" and style == "custom-api":
                note = "Custom API connector · read Actions runs + issues"
            if provider == "openrouter" and style == "byok":
                note = "BYOK api_key · " + note
            items.append({
                "provider": provider,
                "status": "connected",
                "connection_id": conn.get("connection_id") or "",
                "gateway_base_url": conn.get("gateway_base_url") or "",
                "auth_style": style,
                "note": note,
            })
            continue
        restr = next((c for c in restricted if (c.get("provider") or "") == provider), None)
        if restr:
            items.append({
                "provider": provider, "status": "restricted",
                "connection_id": restr.get("connection_id") or "",
                "gateway_base_url": "", "auth_style": "",
                "note": "connector exists, but its policy denies this Sprite (deny-by-default)",
            })
        else:
            items.append({
                "provider": provider, "status": "missing",
                "connection_id": "", "gateway_base_url": "", "auth_style": "",
                "note": "not connected for this Sprite",
            })

    terminal = ["$ sprite-env connectors list"]
    for it in items:
        terminal.append(f"{it['provider']:<11} {it['status']:<10} {it['connection_id'] or '—':<22} {it['note']}")
    terminal.append("policy: deny-by-default · gateway injects credentials · the Sprite sends no Authorization header")
    return {
        "source": info.get("source") or "none",
        "items": items,
        "terminal_lines": terminal,
        "policy": "deny-by-default · the gateway injects credentials · the Sprite sends no Authorization header",
    }


def _x_weighted_len(text: str) -> int:
    """Rough X/Twitter weighted character count (emoji and CJK count as 2)."""
    total = 0
    for ch in text:
        code = ord(ch)
        if code >= 0x1F000 or 0x2600 <= code <= 0x27BF or ch in "—·→":
            total += 2
        elif unicodedata.east_asian_width(ch) in ("W", "F"):
            total += 2
        else:
            total += 1
    return total


def share_text(snap: dict) -> str:
    verdict = snap["verdict"]
    summary = snap["summary"]
    totals = snap["totals"]
    day = snap["hackmas"]["day"]
    emoji = "🧶🔴" if verdict["sweater"] == "red" else "🧶🟢"
    prefix = (
        f"{emoji} Day {day} of Hack-mas: my Ugly Sweater Ops Elf woke on a @flydotio Sprite and read "
        f"{totals['repos']} GitHub repos via Sprites connectors — {verdict['headline']}. "
    )
    suffix = " #Hackmas"
    wisdom = str(summary.get("wisdom") or "").strip()
    text = f"{prefix}Elf wisdom: “{wisdom}”{suffix}"
    if _x_weighted_len(text) > 280:
        # Shrink the elf wisdom first so the hashtag always survives.
        words = wisdom.split(" ")
        while words and _x_weighted_len(f"{prefix}Elf wisdom: “{' '.join(words)}…”{suffix}") > 280:
            words.pop()
        short = " ".join(words).rstrip(",;:— ") + "…"
        text = f"{prefix}Elf wisdom: “{short}”{suffix}"
    if _x_weighted_len(text) > 280:
        # Headline itself is unusually long: hard clip on word boundaries.
        out = ""
        for word in text.split(" "):
            cand = (out + " " + word).strip()
            if _x_weighted_len(cand) > 280:
                break
            out = cand
        text = out.rstrip(",;:— ") + "…"
    return text


def build_snapshot(repos, info, summary, llm, mode, scenario, warnings, now=None) -> dict:
    now = now or now_utc()
    issues = flatten_issues(repos)
    failed_runs = sum(len(r.get("failed_runs") or []) for r in repos)
    failing_repos = [r["full_name"] for r in repos if r.get("failed_runs")]
    sweater = "red" if failed_runs > 0 else "green"
    day = hackmas_day(now)
    hours_left = max(0.0, round((SUBMIT_DEADLINE_KST - now).total_seconds() / 3600.0, 1))

    if sweater == "red":
        label = "NAUGHTY CI"
        headline = f"{failed_runs} failed CI run{'s' if failed_runs != 1 else ''} across {len(failing_repos)} of {len(repos)} repo{'s' if len(repos) != 1 else ''}"
        subline = "Pull the red thread: re-run the broken workflow, then hang the lights back up."
    else:
        label = "NICE CI"
        headline = f"All {len(repos)} repo{'s' if len(repos) != 1 else ''} green — 0 failed runs this morning"
        subline = "Nothing on the naughty list. Santa's pipeline approves this deploy."

    lines = [str(x).strip() for x in (summary.get("lines") or []) if str(x).strip()][:3]
    while len(lines) < 3:
        lines.append("…")

    snap = {
        "agent": AGENT_NAME,
        "version": VERSION,
        "mode": mode,
        "scenario": scenario,
        "generated_at": iso_z(now),
        "generated_at_kst": fmt_kst(now),
        "hackmas": {
            "day": day,
            "days_total": HACKMAS_DAYS,
            "first_day": HACKMAS_FIRST_DAY.isoformat(),
            "last_day": HACKMAS_LAST_DAY.isoformat(),
            "deadline_kst": SUBMIT_DEADLINE_KST.isoformat(),
            "deadline_label": "before midnight PST, Fri Jan 1 · 2027-01-02 17:00 KST",
            "hours_left": hours_left,
            "countdown": countdown_label(now),
        },
        "verdict": {"sweater": sweater, "label": label, "headline": headline, "subline": subline},
        "totals": {
            "repos": len(repos),
            "repos_failing": len(failing_repos),
            "failed_runs": failed_runs,
            "open_issues": len(issues),
        },
        "repos": repos,
        "issues": issues,
        "summary": {
            "lines": lines,
            "wisdom": summary.get("wisdom") or "",
            "source": summary.get("source") or "unknown",
            **({"cost_usd": summary["cost_usd"]} if "cost_usd" in summary else {}),
        },
        "connectors": build_connector_view(info, mode, llm.get("model") if mode == "live" else None),
        "llm": llm,
        "warnings": list(warnings),
    }
    snap["share_text"] = share_text(snap)
    return snap


def build_error_snapshot(message: str, mode: str, now: datetime | None = None) -> dict:
    now = now or now_utc()
    info = {"source": "unreachable", "connections": [], "restricted": [], "available": [], "errors": [message]}
    snap = {
        "agent": AGENT_NAME, "version": VERSION, "mode": mode, "scenario": None,
        "generated_at": iso_z(now), "generated_at_kst": fmt_kst(now),
        "hackmas": {
            "day": hackmas_day(now), "days_total": HACKMAS_DAYS,
            "first_day": HACKMAS_FIRST_DAY.isoformat(), "last_day": HACKMAS_LAST_DAY.isoformat(),
            "deadline_kst": SUBMIT_DEADLINE_KST.isoformat(),
            "deadline_label": "before midnight PST, Fri Jan 1 · 2027-01-02 17:00 KST",
            "hours_left": max(0.0, round((SUBMIT_DEADLINE_KST - now).total_seconds() / 3600.0, 1)),
            "countdown": countdown_label(now),
        },
        "verdict": {
            "sweater": "grey", "label": "NO SIGNAL",
            "headline": "The elf couldn't read GitHub through a connector yet",
            "subline": "Follow sprite-setup.md to connect GitHub + OpenRouter, or run with --demo for mock data.",
        },
        "totals": {"repos": 0, "repos_failing": 0, "failed_runs": 0, "open_issues": 0},
        "repos": [], "issues": [],
        "summary": {
            "lines": [
                "No connector data yet — the loom is idle and the sweater is unplugged.",
                "Connect the github connector in Fly.io → Sprites → Connectors and grant this Sprite access.",
                "Then connect openrouter (managed one-click is fine) for the 3-line summary and elf wisdom.",
            ],
            "wisdom": "Even Santa reads the setup guide before he checks the list.",
            "source": "none",
        },
        "connectors": build_connector_view(info, mode, None),
        "llm": {"provider": "openrouter", "model": os.environ.get("OPS_ELF_MODEL", DEFAULT_MODEL), "ok": False, "note": message[:300]},
        "warnings": [message[:500]],
    }
    snap["share_text"] = share_text(snap)
    return snap


# --------------------------------------------------------------------------- #
# Pipeline: collect -> summarise -> snapshot -> save
# --------------------------------------------------------------------------- #

def run_pipeline(mode: str = "live", scenario: str | None = None, save: bool = True) -> dict:
    warnings: list[str] = []
    now = now_utc()

    if mode == "demo":
        scenario = (scenario or os.environ.get("OPS_ELF_DEMO_SCENARIO") or "red").lower()
        if scenario not in ("red", "green"):
            scenario = "red"
        repos = demo_repos(scenario, now)
        summary = demo_summary(scenario)
        info = demo_connectors()
        llm = {"provider": "openrouter (demo mock)", "model": "demo/elf-mock", "ok": True, "note": "No network call — built-in demo data"}
    else:
        scenario = None
        info = discover_connectors()
        gh = pick_connection(info["connections"], "github")
        orc = pick_connection(info["connections"], "openrouter")
        github_base = os.environ.get("OPS_ELF_GITHUB_GATEWAY", "").strip() or (gh or {}).get("gateway_base_url") or ""
        openrouter_base = os.environ.get("OPS_ELF_OPENROUTER_GATEWAY", "").strip() or (orc or {}).get("gateway_base_url") or ""

        if not github_base:
            hint = ""
            if info.get("errors"):
                hint = " Gateway list errors: " + "; ".join(info["errors"][:1])
            raise GatewayError(
                "No GitHub connector is available to this Sprite. Connect GitHub in Fly.io → Sprites → Connectors, "
                "grant access to this Sprite (name prefix 'ops-elf'), then reload." + hint
            )

        repos = gh_collect(github_base, warnings, now)
        digest = build_digest(repos, now)
        model = (os.environ.get("OPS_ELF_MODEL") or "").strip() or DEFAULT_MODEL
        summary = None
        llm = {"provider": "openrouter", "model": model, "ok": False, "note": ""}
        if openrouter_base:
            attempts: list[str] = []
            for candidate in model_candidates():
                try:
                    summary = llm_summarize(openrouter_base, candidate, digest, warnings, now)
                except GatewayError as exc:
                    attempts.append(f"{candidate}: {str(exc)[:160]}")
                    continue
                used_model = summary.get("model") or candidate
                llm.update({"ok": True, "model": used_model, "note": ""})
                if candidate != model:
                    # the primary model was unavailable (e.g. HTTP 429 on a free pool)
                    llm["requested_model"] = candidate
                    llm["note"] = f"primary {model} unavailable — answered by fallback {candidate}"
                if "cost_usd" in summary:
                    llm["cost_usd"] = summary["cost_usd"]
                break
            if summary is None:
                detail = attempts[-1] if attempts else "no model candidates"
                warnings.append(f"openrouter: {detail[:220]}")
                llm["note"] = detail[:300]
                llm["attempts"] = attempts[:6]
        else:
            warnings.append("No OpenRouter connector is available to this Sprite — using the elf's offline rule-based summary.")
            llm["note"] = "no openrouter connector"
        if summary is None:
            lines, wisdom = offline_summary(digest, now)
            summary = {"lines": lines, "wisdom": wisdom, "source": "elf-offline-fallback (rules, no LLM)"}

    snap = build_snapshot(repos, info, summary, llm, mode, scenario, warnings, now)
    if save:
        save_snapshot(snap)
    return snap


def save_snapshot(snap: dict) -> dict:
    try:
        directory = state_dir()
        directory.mkdir(parents=True, exist_ok=True)
        path = snapshot_path()
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(snap, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)
    except OSError as exc:
        sys.stderr.write(f"[ops-elf] could not save snapshot: {exc}\n")
    return snap


def load_snapshot() -> dict | None:
    try:
        return json.loads(snapshot_path().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def current_snapshot() -> dict:
    snap = load_snapshot()
    if snap is None or snap.get("mode") != RUNTIME["mode"]:
        with STATE_LOCK:
            snap = load_snapshot()
            if snap is None or snap.get("mode") != RUNTIME["mode"]:
                try:
                    snap = run_pipeline(RUNTIME["mode"], RUNTIME["scenario"], save=True)
                except GatewayError as exc:
                    snap = save_snapshot(build_error_snapshot(str(exc), RUNTIME["mode"]))
    return snap


# --------------------------------------------------------------------------- #
# Server-side page rendering (fills public/index.html markers with a snapshot)
# --------------------------------------------------------------------------- #

def _esc(value) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def _safe_url(value) -> str:
    url = str(value or "").strip()
    return url if re.match(r"^https?://", url) else ""


def _swap(template: str, name: str, content: str) -> str:
    pattern = re.compile(r"<!--@" + re.escape(name) + r"@-->.*?<!--/@" + re.escape(name) + r"@-->", re.S)
    new, count = pattern.subn(lambda _m: content, template, count=1)
    if count == 0:
        raise RuntimeError(f"index.html is missing the marker for {name}")
    return new


def _summary_html(lines: list[str]) -> str:
    rows = []
    for idx, line in enumerate(lines[:3], start=1):
        rows.append(
            f'<li><span class="line-no">{idx}</span><span class="line-text">{_esc(line)}</span></li>'
        )
    return "\n".join(rows)


def _naughty_rows(snap: dict) -> str:
    rows = []
    for repo in snap.get("repos") or []:
        for run in repo.get("failed_runs") or []:
            url = _safe_url(run.get("url"))
            label = f"{repo['full_name']} · {run.get('workflow')}"
            head = (
                f'<a href="{_esc(url)}" target="_blank" rel="noopener">{_esc(label)}</a>'
                if url else _esc(label)
            )
            rows.append(
                '<div class="item">'
                f'<div class="item-top">🔥 {head}</div>'
                f'<div class="item-meta">run #{_esc(run.get("run_number"))} · {_esc(run.get("branch"))} · {_esc(run.get("age"))} · “{_esc(run.get("title"))}”</div>'
                '</div>'
            )
    if not rows:
        return '<div class="empty">🎉 Nobody on the naughty list — 0 failed CI runs. The sweater stays green!</div>'
    return "\n".join(rows)


def _wishlist_rows(snap: dict) -> str:
    rows = []
    for issue in snap.get("issues") or []:
        url = _safe_url(issue.get("url"))
        label = f"{issue.get('repo')} #{issue.get('number')}"
        head = (
            f'<a href="{_esc(url)}" target="_blank" rel="noopener">{_esc(label)}</a>'
            if url else _esc(label)
        )
        labels = ", ".join(issue.get("labels") or []) or "no labels"
        rows.append(
            '<div class="item">'
            f'<div class="item-top">💌 {head} — {_esc(issue.get("title"))}</div>'
            f'<div class="item-meta">{_esc(labels)} · 💬 {_esc(issue.get("comments", 0))} · quiet for {_esc(issue.get("age"))}</div>'
            '</div>'
        )
    if not rows:
        return '<div class="empty">💤 No open issues — suspiciously quiet.</div>'
    return "\n".join(rows)


def _connector_badges_html(snap: dict) -> str:
    icons = {"github": "🐙", "openrouter": "🧠"}
    parts = []
    for item in (snap.get("connectors") or {}).get("items") or []:
        provider = item.get("provider") or "?"
        icon = icons.get(provider, "🔌")
        status = item.get("status")
        if status == "connected":
            cid = item.get("connection_id") or "conn"
            parts.append(
                f'<span class="badge ok"><span class="dot"></span>{icon} {_esc(provider)} · connected · {_esc(cid)}</span>'
            )
        elif status == "restricted":
            parts.append(
                f'<span class="badge warn"><span class="dot"></span>{icon} {_esc(provider)} · restricted by policy</span>'
            )
        else:
            parts.append(
                f'<span class="badge bad"><span class="dot"></span>{icon} {_esc(provider)} · not connected</span>'
            )
    if snap.get("mode") == "live":
        parts.append('<span class="badge ok"><span class="dot"></span>LIVE · Sprites gateway</span>')
    else:
        parts.append('<span class="badge warn"><span class="dot"></span>DEMO MODE · mock data, no keys</span>')
    parts.append('<span class="badge policy"><span class="dot" style="background:#6366f1"></span>deny-by-default policy</span>')
    return "\n".join(parts)


def _connector_terminal_html(snap: dict) -> str:
    """Render the connector badge block as a `sprite-env connectors list` terminal."""
    items = (snap.get("connectors") or {}).get("items") or []
    status_cls = {"connected": "cmd-ok", "restricted": "cmd-warn", "missing": "cmd-bad"}
    out = ['<span class="cmd-prompt">$ sprite-env connectors list</span>']
    for it in items:
        provider = _esc(f"{it.get('provider') or '?':<11}")
        status = str(it.get("status") or "missing")
        status_html = f'<span class="{status_cls.get(status, "cmd-bad")}">{_esc(f"{status:<10}")}</span>'
        cid = _esc(f"{(it.get('connection_id') or '—'):<22}")
        note = _esc(it.get("note") or "")
        out.append(f"{provider} {status_html} {cid} {note}")
    out.append(
        '<span class="cmd-note">policy: deny-by-default · gateway injects credentials · the Sprite sends no Authorization header</span>'
    )
    return "\n".join(out)


def _warnings_block_html(snap: dict) -> str:
    """Raw gateway errors are for /api/status operators, never for the public page.

    Live mode renders nothing here (the `warnings` list stays in /api/status); the
    demo build keeps the box so local previews can see their own fixture warnings.
    """
    if snap.get("mode") != "demo":
        return ""
    warnings = snap.get("warnings") or []
    if not warnings:
        return ""
    items = "".join(f"<li>{_esc(w)}</li>" for w in warnings[:5])
    return f'<div class="warnbox"><strong>⚠ ELF NOTES</strong><ul>{items}</ul></div>'


def _demo_controls_html(snap: dict) -> str:
    """The BREAK CI / FIX CI buttons only exist in demo mode.

    They call POST /api/demo/scenario, which is demo-only (400 in live mode), so the
    live dashboard must not render them at all — CSS hiding is not enough.
    """
    if snap.get("mode") != "demo":
        return ""
    return (
        '<span class="demo-controls">\n'
        '        <button type="button" id="btn-red" onclick="setScenario(\'red\')">😈 BREAK CI (DEMO RED)</button>\n'
        '        <button type="button" id="btn-green" onclick="setScenario(\'green\')">🎁 FIX CI (DEMO GREEN)</button>\n'
        '      </span>'
    )


def build_page_parts(snap: dict) -> dict:
    verdict = snap["verdict"]
    totals = snap["totals"]
    summary = snap["summary"]
    hk = snap["hackmas"]
    now_kst = parse_iso(snap["generated_at"]) or now_utc()
    now_kst = now_kst.astimezone(KST)

    meta_bits = [
        f"generated {snap.get('generated_at_kst') or '—'}",
        f"day {hk['day']}/{hk['days_total']}",
        f"mode: {snap.get('mode')}",
        f"summary: {summary.get('source')}",
    ]
    if summary.get("cost_usd") is not None:
        meta_bits.append(f"LLM cost ${summary.get('cost_usd'):.5f}")
    if snap.get("mode") == "live":
        meta_bits.append(f"model: {snap.get('llm', {}).get('model') or DEFAULT_MODEL}")

    parts = {
        "PAGE_TITLE": _esc(
            f"Ugly Sweater Ops Elf — Day {hk['day']} of Hack-mas · {verdict['label']}"
        ),
        "RIBBON_DAY": _esc(f"DAY {hk['day']} OF HACK-MAS"),
        "RIBBON_SUB": _esc(
            now_kst.strftime("%a · %b %d, %Y · %H:%M KST").upper()
        ),
        "COUNTDOWN": _esc(hk.get("countdown") or countdown_label(now_kst)),
        "DEADLINE_LINE": _esc("Submissions close " + (hk.get("deadline_label") or "")),
        "VERDICT_BADGE": _esc(verdict["label"]),
        "VERDICT_LINE": _esc(verdict["headline"]),
        "VERDICT_SUB": _esc(verdict["subline"]),
        "STAT_REPOS": _esc(totals["repos"]),
        "STAT_RUNS": _esc(totals["failed_runs"]),
        "STAT_ISSUES": _esc(totals["open_issues"]),
        "SUMMARY_LINES": _summary_html(summary.get("lines") or []),
        "SUMMARY_SOURCE": _esc("via " + str(summary.get("source") or "unknown")),
        "WISDOM": _esc(f"“{summary.get('wisdom') or ''}”"),
        "NAUGHTY_TITLE": _esc(f"🎁 NAUGHTY LIST — FAILED CI RUNS ({totals['failed_runs']})"),
        "NAUGHTY_LIST": _naughty_rows(snap),
        "WISHLIST_TITLE": _esc(f"💌 WISHLIST — OPEN ISSUES ({totals['open_issues']})"),
        "WISHLIST_LIST": _wishlist_rows(snap),
        "CONN_BADGES": _connector_badges_html(snap),
        "CONN_TERMINAL": _connector_terminal_html(snap),
        "DEMO_CONTROLS": _demo_controls_html(snap),
        "WARNINGS_BLOCK": _warnings_block_html(snap),
        "META_LINE": _esc(" · ".join(meta_bits)),
        "MODE_BADGE": _esc("LIVE · RUNNING ON A FLY.IO SPRITE" if snap.get("mode") == "live" else "DEMO MODE · MOCK DATA"),
        "SHARE_TEXT": _esc(snap.get("share_text") or ""),
    }
    return parts


def _public_snapshot(snap: dict) -> dict:
    """Snapshot as embedded in the public page: no raw gateway error text.

    /api/status keeps the full snapshot (including `warnings` and `llm.note`) for the
    operator; the rendered dashboard only carries what it displays.
    """
    if (snap.get("mode") or "live") == "demo":
        return snap
    out = dict(snap)
    out.pop("warnings", None)
    llm = dict(snap.get("llm") or {})
    for key in ("note", "attempts"):
        llm.pop(key, None)
    out["llm"] = llm
    return out


def render_page(snap: dict, template: str | None = None) -> str:
    tpl = template if template is not None else INDEX_PATH.read_text(encoding="utf-8")
    page = tpl
    sweater = snap["verdict"]["sweater"]
    mode = snap.get("mode") or "live"
    body_cls = f"sweater-{sweater} mode-{mode}"
    page = re.sub(
        r'<body id="body"[^>]*>',
        lambda _m: (
            f'<body id="body" class="{_esc(body_cls)}" '
            f'data-deadline="{_esc(SUBMIT_DEADLINE_KST.isoformat())}" '
            f'data-generated="{_esc(snap.get("generated_at") or "")}">'
        ),
        page,
        count=1,
    )
    boot = (
        json.dumps(_public_snapshot(snap), ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )
    page = re.sub(
        r'\n<script id="boot">.*?</script>',
        lambda _m: f'\n<script id="boot">window.__SNAPSHOT__ = {boot};</script>',
        page,
        count=1,
        flags=re.S,
    )
    parts = build_page_parts(snap)
    share = parts.pop("SHARE_TEXT", "")
    for name, content in parts.items():
        page = _swap(page, name, content)
    page = re.sub(
        r'(<button[^>]*id="btn-copy"[^>]*data-share=")[^"]*(")',
        lambda m: m.group(1) + share + m.group(2),
        page,
        count=1,
    )
    return page


# --------------------------------------------------------------------------- #
# HTTP server
# --------------------------------------------------------------------------- #

CSP = (
    "default-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "script-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; "
    "connect-src 'self'; "
    "base-uri 'none'; "
    "form-action 'none'; "
    "frame-ancestors 'self'"
)


class ElfHandler(BaseHTTPRequestHandler):
    server_version = f"UglySweaterOpsElf/{VERSION}"
    protocol_version = "HTTP/1.1"

    # quieter logs
    def log_message(self, fmt, *args):  # noqa: A003
        sys.stderr.write("[ops-elf] %s %s\n" % (self.address_string(), fmt % args))

    # ---- helpers -------------------------------------------------------- #
    def _send(self, code: int, body: bytes, ctype: str = "application/json; charset=utf-8", extra: dict | None = None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Content-Security-Policy", CSP)
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, code: int, doc: dict):
        self._send(code, json.dumps(doc, ensure_ascii=False).encode("utf-8"))

    def _read_json_body(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0 or length > 32_768:
            return {}
        raw = self.rfile.read(length)
        try:
            doc = json.loads(raw.decode("utf-8") or "{}")
            return doc if isinstance(doc, dict) else {}
        except (UnicodeDecodeError, json.JSONDecodeError):
            return {}

    # ---- GET ------------------------------------------------------------ #
    def do_GET(self):  # noqa: N802
        path = self.path.split("?", 1)[0].rstrip("/") or "/"

        if path in ("/", "/index.html"):
            try:
                snap = current_snapshot()
                page = render_page(snap).encode("utf-8")
                self._send(200, page, "text/html; charset=utf-8")
            except Exception as exc:  # noqa: BLE001
                self._json(500, {"ok": False, "error": f"render failed: {exc}"})
            return

        if path == "/api/status":
            snap = current_snapshot()
            self._json(200, {
                "ok": True,
                "agent": AGENT_NAME,
                "version": VERSION,
                "mode": RUNTIME["mode"],
                "scenario": RUNTIME["scenario"],
                "now_utc": iso_z(now_utc()),
                "now_kst": fmt_kst(now_utc()),
                "sweater": snap["verdict"]["sweater"],
                "verdict": snap["verdict"],
                "totals": snap["totals"],
                "connectors": snap["connectors"],
                "snapshot": snap,
            })
            return

        if path == "/api/healthz":
            self._json(200, {"ok": True, "agent": AGENT_NAME, "version": VERSION, "mode": RUNTIME["mode"]})
            return

        if path == "/api/share":
            snap = current_snapshot()
            self._json(200, {"ok": True, "text": snap.get("share_text") or ""})
            return

        if path == "/favicon.ico":
            self._send(204, b"", "image/x-icon")
            return

        if path == "/robots.txt":
            self._send(200, b"User-agent: *\nAllow: /\n", "text/plain; charset=utf-8")
            return

        self._json(404, {"ok": False, "error": "not found", "hint": "GET /, /api/status, /api/healthz, /api/share"})

    def do_HEAD(self):  # noqa: N802
        self.do_GET()

    # ---- POST ----------------------------------------------------------- #
    def do_POST(self):  # noqa: N802
        path = self.path.split("?", 1)[0].rstrip("/") or "/"
        body = self._read_json_body()

        if path == "/api/run":
            mode = RUNTIME["mode"]
            if mode == "live":
                now_ts = time.time()
                if now_ts - LAST_LIVE_RUN["ts"] < LIVE_RUN_MIN_INTERVAL_S:
                    wait = int(LIVE_RUN_MIN_INTERVAL_S - (now_ts - LAST_LIVE_RUN["ts"])) + 1
                    self._json(429, {"ok": False, "error": f"The elf is catching its breath — try again in {wait}s."})
                    return
            scenario = body.get("scenario") if mode == "demo" else None
            with STATE_LOCK:
                if mode == "live":
                    LAST_LIVE_RUN["ts"] = time.time()
                try:
                    snap = run_pipeline(mode, scenario or RUNTIME["scenario"], save=True)
                    self._json(200, {"ok": True, "snapshot": snap})
                except GatewayError as exc:
                    self._json(502, {"ok": False, "error": str(exc)})
                except Exception as exc:  # noqa: BLE001
                    self._json(500, {"ok": False, "error": f"unexpected error: {exc}"})
            return

        if path == "/api/demo/scenario":
            if RUNTIME["mode"] != "demo":
                self._json(400, {"ok": False, "error": "demo scenarios are only available with --demo"})
                return
            scenario = str(body.get("scenario") or "").lower()
            if scenario not in ("red", "green"):
                self._json(400, {"ok": False, "error": "scenario must be 'red' or 'green'"})
                return
            with STATE_LOCK:
                RUNTIME["scenario"] = scenario
                snap = run_pipeline("demo", scenario, save=True)
            self._json(200, {"ok": True, "scenario": scenario, "snapshot": snap})
            return

        self._json(404, {"ok": False, "error": "not found", "hint": "POST /api/run, POST /api/demo/scenario (demo only)"})


class ElfServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def _print_once_summary(snap: dict, quiet: bool = False):
    if quiet:
        v = snap["verdict"]
        t = snap["totals"]
        print(
            f"[ops-elf] {snap['generated_at_kst']} | day {snap['hackmas']['day']} | {v['sweater'].upper()} {v['label']} | "
            f"repos={t['repos']} failed_runs={t['failed_runs']} open_issues={t['open_issues']} | summary={snap['summary']['source']}"
        )
    else:
        print(json.dumps(snap, ensure_ascii=False, indent=2))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="server.py",
        description="Ugly Sweater Ops Elf — a Fly.io Sprites personal agent with a gloriously tacky sweater dashboard.",
    )
    parser.add_argument("--demo", action="store_true", help="Serve/run with built-in mock data (no network, no keys).")
    parser.add_argument("--scenario", choices=["red", "green"], default=None, help="Demo scenario: red (failing CI) or green (all clear).")
    parser.add_argument("--host", default=os.environ.get("OPS_ELF_HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("OPS_ELF_PORT") or os.environ.get("PORT") or "8080"))
    parser.add_argument("--once", action="store_true", help="Run one morning collection + summary, save the snapshot, print it, exit.")
    parser.add_argument("--dump-html", metavar="PATH", help="Render the dashboard HTML with current data into PATH and exit.")
    parser.add_argument("--show", action="store_true", help="Print the saved snapshot JSON and exit.")
    parser.add_argument("--quiet", action="store_true", help="With --once: print a single summary line instead of JSON.")
    args = parser.parse_args(argv)

    mode = "demo" if (args.demo or os.environ.get("OPS_ELF_MODE", "").lower() == "demo") else "live"
    RUNTIME["mode"] = mode
    RUNTIME["scenario"] = args.scenario or (os.environ.get("OPS_ELF_DEMO_SCENARIO") if mode == "demo" else None)

    if args.show:
        snap = load_snapshot()
        if snap is None:
            print("no snapshot yet", file=sys.stderr)
            return 1
        print(json.dumps(snap, ensure_ascii=False, indent=2))
        return 0

    if args.once:
        try:
            snap = run_pipeline(mode, RUNTIME["scenario"], save=True)
        except GatewayError as exc:
            print(f"[ops-elf] run failed: {exc}", file=sys.stderr)
            return 1
        _print_once_summary(snap, quiet=args.quiet)
        return 0

    if args.dump_html:
        try:
            snap = run_pipeline(mode, RUNTIME["scenario"], save=(mode == "live"))
        except GatewayError as exc:
            snap = build_error_snapshot(str(exc), mode)
        out = Path(args.dump_html)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render_page(snap), encoding="utf-8")
        print(f"wrote {out} ({snap['verdict']['sweater']} sweater, day {snap['hackmas']['day']})")
        return 0

    # serve
    snap = load_snapshot()
    if snap is None or snap.get("mode") != mode:
        try:
            snap = run_pipeline(mode, RUNTIME["scenario"], save=True)
        except GatewayError as exc:
            snap = save_snapshot(build_error_snapshot(str(exc), mode))
    banner = f"Ugly Sweater Ops Elf v{VERSION} — http://{args.host}:{args.port}  [{mode.upper()}"
    if mode == "demo":
        banner += f" · scenario={RUNTIME['scenario'] or 'red'}"
    banner += f"]  {snap['verdict']['label']} · day {snap['hackmas']['day']}"
    print(banner, flush=True)

    server = ElfServer((args.host, args.port), ElfHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[ops-elf] shutting down — bye!", flush=True)
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
