#!/usr/bin/env python3
"""Offline self-tests for Ugly Sweater Ops Elf (no network, no keys).

Run from the repo root:

    python3 -m unittest discover -s tests -v

The tests mock server.http_json so the live pipeline (Sprites gateway ->
github connector + openrouter connector) can be exercised without a Sprite.
"""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import server  # noqa: E402


GATEWAY_LIST = {
    "connections": [
        {"id": "conn_gh_test123", "provider": "github", "connection_type": "oauth", "gateway_base_url": "http://sprite.internal/v1/gateway/github/conn_gh_test123"},
        {"id": "conn_or_test456", "provider": "openrouter", "connection_type": "api_key", "gateway_base_url": "http://sprite.internal/v1/gateway/openrouter/conn_or_test456"},
    ],
    "restricted": [{"id": "conn_box_restricted", "provider": "box"}],
    "available": [{"provider": "pinecone"}],
}

RUNS_RED = {
    "workflow_runs": [
        {"id": 1, "name": "Deploy", "display_title": "Fix rounding", "run_number": 12, "head_branch": "main", "html_url": "https://github.com/acme/web/actions/runs/1", "updated_at": "2026-12-27T00:00:00Z"},
        {"id": 2, "name": "Lint", "display_title": "trim coal", "run_number": 11, "head_branch": "main", "html_url": "https://github.com/acme/web/actions/runs/2", "updated_at": "2026-12-26T12:00:00Z"},
    ]
}

ISSUES = [
    {"number": 7, "title": "Sweater too ugly", "html_url": "https://github.com/acme/web/issues/7", "labels": [{"name": "bug"}], "comments": 2, "user": {"login": "elf"}, "created_at": "2026-12-20T00:00:00Z", "updated_at": "2026-12-21T00:00:00Z"},
    {"number": 8, "title": "A pull request, not an issue", "pull_request": {"url": "x"}, "html_url": "https://github.com/acme/web/pull/8", "labels": [], "comments": 0, "user": {"login": "bot"}, "created_at": "2026-12-20T00:00:00Z", "updated_at": "2026-12-20T00:00:00Z"},
]

LLM_BODY = {
    "model": "openrouter/test-model",
    "choices": [{"message": {"content": json.dumps({
        "lines": ["acme/web · Deploy is red (run #12, main).", "Oldest wish: acme/web #7 Sweater too ugly.", "Today: re-run Deploy and close #7."],
        "wisdom": "Red is a season color, not a build status.",
    })}}],
    "usage": {"cost": 0.00042},
}


def fake_http_json(url, method="GET", payload=None, timeout=25.0):
    if url.endswith("/v1/gateway/list"):
        return 200, GATEWAY_LIST
    if "/gateway/github/conn_gh_test123/repos/" in url and "/actions/runs" in url:
        return 200, RUNS_RED
    if "/gateway/github/conn_gh_test123/repos/" in url and "/issues" in url:
        return 200, ISSUES
    if "/gateway/openrouter/conn_or_test456/v1/chat/completions" in url:
        assert payload["model"] == "openrouter/test-model", payload
        return 200, LLM_BODY
    raise server.GatewayError(f"unexpected URL in test: {url}")


class ElfTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, {
            "OPS_ELF_STATE_DIR": self.tmp.name,
            "OPS_ELF_REPOS": "acme/web",
            "OPS_ELF_MODEL": "openrouter/test-model",
        })
        self.env.start()
        # make sure no stray overrides from a real environment leak in
        for key in ("OPS_ELF_GITHUB_GATEWAY", "OPS_ELF_OPENROUTER_GATEWAY", "OPS_ELF_GATEWAY_LIST_URL", "OPS_ELF_MODE"):
            os.environ.pop(key, None)

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    # ---- connectors ---------------------------------------------------- #
    def test_discover_connectors_parses_gateway_list(self):
        with mock.patch.object(server, "http_json", side_effect=fake_http_json):
            info = server.discover_connectors()
        self.assertIn("gateway-list", info["source"])
        self.assertEqual([c["provider"] for c in info["connections"]], ["github", "openrouter"])
        self.assertEqual(info["connections"][0]["connection_id"], "conn_gh_test123")
        self.assertEqual(info["restricted"][0]["provider"], "box")
        view = server.build_connector_view(info, "live", "openrouter/test-model")
        self.assertEqual([i["status"] for i in view["items"]], ["connected", "connected"])
        # the gateway's connection_type=api_key is a BYOK key, not a Sprites-managed one
        self.assertEqual([i["auth_style"] for i in view["items"]], ["oauth", "byok"])
        self.assertTrue(any("connected" in line for line in view["terminal_lines"]))
        self.assertTrue(any("BYOK" in line for line in view["terminal_lines"]))

    def test_custom_api_connector_is_promoted_and_marked_custom_api(self):
        gateway = {"connections": [{
            "id": "conn_custom_gh", "provider": "custom_api", "connection_type": "oauth",
            "provider_account_id": "github", "base_api_url": "https://api.github.com",
            "gateway_base_url": "http://sprite.internal/v1/gateway/custom_api/conn_custom_gh",
        }]}
        with mock.patch.object(server, "http_json", return_value=(200, gateway)):
            info = server.discover_connectors()
        view = server.build_connector_view(info, "live", "openrouter/test-model")
        gh = view["items"][0]
        self.assertEqual(gh["provider"], "github")
        self.assertEqual(gh["status"], "connected")
        self.assertEqual(gh["auth_style"], "custom-api")

    def test_missing_connector_is_reported_not_faked(self):
        info = {"source": "gateway-list", "connections": [], "restricted": [{"provider": "github", "connection_id": "conn_x"}]}
        view = server.build_connector_view(info, "live", None)
        status = {i["provider"]: i["status"] for i in view["items"]}
        self.assertEqual(status, {"github": "restricted", "openrouter": "missing"})

    # ---- github -------------------------------------------------------- #
    def test_gh_collect_reads_runs_and_filters_pull_requests(self):
        with mock.patch.object(server, "http_json", side_effect=fake_http_json):
            repos = server.gh_collect("http://sprite.internal/v1/gateway/github/conn_gh_test123", [], server.now_utc())
        self.assertEqual(len(repos), 1)
        repo = repos[0]
        self.assertEqual(repo["full_name"], "acme/web")
        self.assertEqual([r["workflow"] for r in repo["failed_runs"]], ["Deploy", "Lint"])
        self.assertEqual(len(repo["open_issues"]), 1)  # the PR was filtered out
        self.assertEqual(repo["open_issues"][0]["number"], 7)

    def test_gh_collect_records_error_per_repo(self):
        def boom(url, **kw):
            raise server.GatewayError("HTTP 403 from gateway (connector denied)")
        with mock.patch.object(server, "http_json", side_effect=boom):
            repos = server.gh_collect("http://sprite.internal/v1/gateway/github/conn_gh_test123", [], server.now_utc())
        self.assertEqual(repos[0]["failed_runs"], [])
        self.assertIn("403", repos[0]["error"])

    # ---- openrouter ---------------------------------------------------- #
    def test_llm_summarize_parses_lines_wisdom_and_cost(self):
        digest = {"repos": []}
        with mock.patch.object(server, "http_json", side_effect=fake_http_json):
            summary = server.llm_summarize(
                "http://sprite.internal/v1/gateway/openrouter/conn_or_test456",
                "openrouter/test-model", digest, [], server.now_utc(),
            )
        self.assertEqual(len(summary["lines"]), 3)
        self.assertIn("Red is a season color", summary["wisdom"])
        self.assertEqual(summary["cost_usd"], 0.00042)
        self.assertEqual(summary["model"], "openrouter/test-model")

    def test_openrouter_chat_url_handles_v1_suffix(self):
        self.assertEqual(server.openrouter_chat_url("http://g/openrouter/conn_1"), "http://g/openrouter/conn_1/v1/chat/completions")
        self.assertEqual(server.openrouter_chat_url("http://g/openrouter/conn_1/v1"), "http://g/openrouter/conn_1/v1/chat/completions")

    def test_llm_summarize_disables_reasoning_tokens(self):
        seen = {}

        def capture(url, method="GET", payload=None, timeout=25.0):
            seen.update(payload or {})
            return 200, LLM_BODY

        with mock.patch.object(server, "http_json", side_effect=capture):
            server.llm_summarize(
                "http://sprite.internal/v1/gateway/openrouter/conn_or_test456",
                "openrouter/test-model", {"repos": []}, [], server.now_utc(),
            )
        self.assertEqual(seen.get("reasoning"), {"enabled": False})
        self.assertEqual(seen.get("model"), "openrouter/test-model")

    def test_pipeline_falls_back_to_next_free_model_when_primary_is_429(self):
        def http(url, method="GET", payload=None, timeout=25.0):
            if url.endswith("/v1/gateway/list"):
                return 200, GATEWAY_LIST
            if "/actions/runs" in url:
                return 200, RUNS_RED
            if "/issues" in url:
                return 200, ISSUES
            if "chat/completions" in url:
                if payload["model"] == "openrouter/test-model":
                    raise server.GatewayError("HTTP 429 from gateway: upstream_provider_shared_pool")
                self.assertEqual(payload["model"], "openrouter/backup-free")
                return 200, {**LLM_BODY, "model": "openrouter/backup-free"}
            raise server.GatewayError("unexpected " + url)

        os.environ["OPS_ELF_MODEL_FALLBACKS"] = "openrouter/backup-free"
        try:
            with mock.patch.object(server, "http_json", side_effect=http):
                snap = server.run_pipeline("live", None, save=True)
        finally:
            os.environ.pop("OPS_ELF_MODEL_FALLBACKS", None)
        self.assertTrue(snap["llm"]["ok"])
        self.assertEqual(snap["llm"]["requested_model"], "openrouter/backup-free")
        self.assertEqual(snap["summary"]["source"], "openrouter · openrouter/backup-free")
        self.assertEqual(snap["warnings"], [])
        self.assertNotIn("elf-offline-fallback", snap["summary"]["source"])

    # ---- pipeline ------------------------------------------------------ #
    def test_live_pipeline_red_then_green(self):
        with mock.patch.object(server, "http_json", side_effect=fake_http_json):
            red = server.run_pipeline("live", None, save=True)
        self.assertEqual(red["mode"], "live")
        self.assertEqual(red["verdict"]["sweater"], "red")
        self.assertEqual(red["verdict"]["label"], "NAUGHTY CI")
        self.assertEqual(red["totals"], {"repos": 1, "repos_failing": 1, "failed_runs": 2, "open_issues": 1})
        self.assertEqual(red["summary"]["source"], "openrouter · openrouter/test-model")
        self.assertEqual([i["status"] for i in red["connectors"]["items"]], ["connected", "connected"])
        self.assertEqual(red["llm"]["ok"], True)
        self.assertEqual(red["hackmas"]["day"], server.hackmas_day())
        self.assertTrue(Path(self.tmp.name, "snapshot.json").exists())
        self.assertLessEqual(len(red["share_text"]), 280)
        self.assertIn("@flydotio", red["share_text"])

        def green_http(url, method="GET", payload=None, timeout=25.0):
            if url.endswith("/v1/gateway/list"):
                return 200, GATEWAY_LIST
            if "/actions/runs" in url:
                return 200, {"workflow_runs": []}
            if "/issues" in url:
                return 200, ISSUES
            if "chat/completions" in url:
                return 200, LLM_BODY
            raise server.GatewayError("unexpected " + url)

        with mock.patch.object(server, "http_json", side_effect=green_http):
            green = server.run_pipeline("live", None, save=True)
        self.assertEqual(green["verdict"]["sweater"], "green")
        self.assertEqual(green["verdict"]["label"], "NICE CI")
        self.assertEqual(green["totals"]["failed_runs"], 0)
        self.assertEqual(server.load_snapshot()["verdict"]["sweater"], "green")

    def test_live_pipeline_falls_back_to_rules_when_openrouter_denied(self):
        def http(url, method="GET", payload=None, timeout=25.0):
            if url.endswith("/v1/gateway/list"):
                return 200, GATEWAY_LIST
            if "/actions/runs" in url:
                return 200, RUNS_RED
            if "/issues" in url:
                return 200, ISSUES
            if "chat/completions" in url:
                raise server.GatewayError("HTTP 403 from gateway (connector denied)")
            raise server.GatewayError("unexpected " + url)

        with mock.patch.object(server, "http_json", side_effect=http):
            snap = server.run_pipeline("live", None, save=True)
        self.assertEqual(snap["verdict"]["sweater"], "red")
        self.assertEqual(len(snap["summary"]["lines"]), 3)
        self.assertIn("elf-offline-fallback", snap["summary"]["source"])
        self.assertFalse(snap["llm"]["ok"])
        self.assertTrue(any("openrouter" in w for w in snap["warnings"]))

    def test_live_pipeline_without_github_connector_raises(self):
        def empty_list(url, method="GET", payload=None, timeout=25.0):
            if url.endswith("/v1/gateway/list"):
                return 200, {"connections": [], "restricted": [], "available": []}
            raise server.GatewayError("unexpected " + url)

        with mock.patch.object(server, "http_json", side_effect=empty_list):
            with self.assertRaises(server.GatewayError):
                server.run_pipeline("live", None, save=True)

    # ---- demo + rendering ---------------------------------------------- #
    def test_demo_red_and_green_rendering(self):
        for scenario, sweater, label, needle in (
            ("red", "red", "NAUGHTY CI", "3 failed CI runs across 2 of 3 repos"),
            ("green", "green", "NICE CI", "All 3 repos green"),
        ):
            snap = server.run_pipeline("demo", scenario, save=False)
            self.assertEqual(snap["verdict"]["sweater"], sweater)
            page = server.render_page(snap)
            self.assertIn(f'class="sweater-{sweater} mode-demo"', page)
            self.assertIn(label, page)
            self.assertIn(needle, page)
            self.assertNotIn("<!--@", page)  # every marker was swapped
            self.assertIn("window.__SNAPSHOT__ = {", page)
            self.assertEqual(page.count('class="item"'), 7 if scenario == "red" else 3)

    def test_error_snapshot_renders_grey(self):
        snap = server.build_error_snapshot("No GitHub connector", "live")
        self.assertEqual(snap["verdict"]["sweater"], "grey")
        page = server.render_page(snap)
        self.assertIn("sweater-grey mode-live", page)
        self.assertIn("NO SIGNAL", page)
        # the operator detail stays in /api/status (snap["warnings"]), not on the public page
        self.assertEqual(snap["warnings"], ["No GitHub connector"])
        self.assertNotIn("No GitHub connector", page)

    def test_live_page_hides_demo_buttons_and_raw_warnings(self):
        def http(url, method="GET", payload=None, timeout=25.0):
            if url.endswith("/v1/gateway/list"):
                return 200, GATEWAY_LIST
            if "/actions/runs" in url:
                return 200, RUNS_RED
            if "/issues" in url:
                return 200, ISSUES
            if "chat/completions" in url:
                raise server.GatewayError("HTTP 402 from http://sprite.internal/v1/gateway/openrouter/conn_or_test456/v1/chat/completions: insufficient credits")
            raise server.GatewayError("unexpected " + url)

        os.environ["OPS_ELF_MODEL_FALLBACKS"] = ""
        try:
            with mock.patch.object(server, "http_json", side_effect=http):
                snap = server.run_pipeline("live", None, save=False)
        finally:
            os.environ.pop("OPS_ELF_MODEL_FALLBACKS", None)
        self.assertTrue(any("openrouter" in w for w in snap["warnings"]))  # kept for /api/status
        page = server.render_page(snap)
        self.assertNotIn("BREAK CI", page)
        self.assertNotIn("FIX CI", page)
        self.assertNotIn('id="btn-red"', page)
        self.assertNotIn('id="btn-green"', page)
        self.assertNotIn("ELF NOTES", page)
        self.assertNotIn("insufficient credits", page)
        self.assertNotIn('<div class="warnbox">', page)

        demo = server.render_page(server.run_pipeline("demo", "red", save=False))
        self.assertIn("BREAK CI", demo)
        self.assertIn("FIX CI", demo)
        self.assertIn('id="btn-red"', demo)
        self.assertIn('id="btn-green"', demo)

    def test_html_is_escaped(self):
        repo = {"full_name": "acme/<script>", "owner": "acme", "name": "x", "failed_runs": [
            {"workflow": "<img src=x onerror=alert(1)>", "title": "\"quoted\"", "run_number": 1, "branch": "b", "url": "javascript:alert(1)", "age": "1h ago"}
        ], "open_issues": [], "error": None}
        snap = server.build_snapshot([repo], {"connections": []}, {"lines": ["a<b", "c", "d"], "wisdom": "<script>!", "source": "t"}, {"model": "m"}, "live", None, [], server.now_utc())
        page = server.render_page(snap)
        self.assertNotIn("<script>alert", page)
        self.assertNotIn("<img src=x", page)
        self.assertNotIn('href="javascript:', page)
        self.assertIn("&lt;script&gt;", page)


if __name__ == "__main__":
    unittest.main(verbosity=2)
