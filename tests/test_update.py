"""Regression coverage with fake Google identities and response data."""

from datetime import date
import json
import os
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlparse

import httpx
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from agent.auth import OAuth
from agent.core import ORIGIN, Plan, Problem, Settings, periods
from agent.planner import Planner
from agent.reports import Batch, Row, number
from agent.server import Ask, Service, create
from tests.test_auth import Memory
from tests.test_google import account


class Conversation(TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        for module in ("catalog", "inventory"):
            self.enterContext(patch("agent." + module + ".HOME", self.home))
        self.enterContext(patch.object(Planner, "warmup", return_value="Skipped"))
        vault = Memory({c * 64: dict(email=c + "@example.invalid") for c in "abcdef"})
        self.s = Service(Settings(), OAuth(vault))
        self.s.planner.plan = Mock(side_effect=Problem("Model offline."))
        self.read = []

        def read(r, p, w):
            self.read.append((r.key, p.tool, p.metric, w))
            return Batch(
                r.currency,
                [Row(str(w[0]) if w else "", "id", "app", {p.metric: number(7)})],
            )

        for key in self.s.registry.readers:
            self.s.registry.readers[key] = read
        self.s.inventory = [
            account("admob").model_copy(
                update=dict(name="Pub " + c, owner=c * 64, id="pub-" + str(i) * 16)
            )
            for i, c in enumerate("abcdef", 1)
        ]
        self.s.inventory.append(account("ga4").model_copy(update=dict(owner="a" * 64)))
        self.c = TestClient(create(self.s), base_url=ORIGIN, headers={"X-Voice": "1"})
        self.c.post(
            "/api/unlock", headers={"X-Launch": self.s.launch}
        ).raise_for_status()

    def ask(self, q, **kwargs):
        return self.s.ask(Ask(question=q, **kwargs))

    def test_two_clarifications_then_followup(self):
        self.assertEqual(self.ask("How much did we earn yesterday?")["slot"], "source")
        reply = self.ask("AdMob")
        self.assertEqual(reply["slot"], "account")
        self.assertEqual(len(reply["choices"]), 7)
        self.assertEqual(self.ask("fifth")["identity"], "e@example.invalid")
        self.assertEqual(
            self.ask("What about last month?")["plan"]["period"], "last_month"
        )
        self.assertEqual(self.read[-1][0], self.s.inventory[4].key)
        self.s.planner.plan.assert_not_called()

    def test_realtime_not_cached(self):
        for _ in range(2):
            out = self.ask("GA4 active users right now")
            self.assertEqual(out["cards"][0]["value"], "7")
        self.assertEqual(len(self.read), 2)
        self.assertEqual(self.read[-1][1], "realtime")

    def test_rolling_days(self):
        plan = self.ask(
            "AdMob revenue for the last 14 days", scope=self.s.inventory[0].key
        )["plan"]
        a, b = periods(Plan.model_validate(plan), "UTC", date(2026, 12, 25))[0]
        self.assertEqual((b - a).days, 13)

    def test_shared_access_does_not_duplicate_revenue(self):
        self.s.inventory.append(
            self.s.inventory[0].model_copy(update={"owner": "b" * 64})
        )
        result = self.ask("Show AdMob earnings yesterday across all accounts")
        self.assertEqual(len(self.read), 6)
        self.assertEqual(result["portfolio"][0]["cards"][0]["value"], "42 USD")
        self.assertTrue(any("once" in w for w in result["warnings"]))
        self.assertFalse(any(self.home.glob("*.sqlite*")))

    def test_explicit_source_switch_does_not_leak(self):
        reply = self.ask("GA4 revenue last month", scope=self.s.inventory[0].key)
        self.assertEqual(reply["type"], "message")
        self.assertFalse(self.read)

    def test_no_matching_source_never_returns_unrelated_portfolio(self):
        self.s.inventory = self.s.inventory[-1:]
        with self.assertRaises(Problem):
            self.ask("AdMob revenue yesterday", scope="__all__")
        self.assertFalse(self.read)

    def test_novel_phrase_goes_to_model(self):
        self.s.planner.plan.side_effect = None
        self.s.planner.plan.return_value = Plan(tool="ga4", metric="events")
        self.assertEqual(
            self.ask("Count the activities logged in our analytics stream")["plan"][
                "metric"
            ],
            "events",
        )
        self.s.planner.plan.assert_called_once()

    def test_conversation_without_login(self):
        self.s.inventory = []
        self.s.planner.converse = Mock(return_value="A click is an interaction.")
        self.assertEqual(
            self.ask("Explain click through rate")["answer"],
            "A click is an interaction.",
        )
        self.assertFalse(self.read)

    def test_voice_socket_scope_language_and_text_context(self):
        key = self.s.inventory[2].key
        with self.c.websocket_connect(
            "ws://127.0.0.1:8765/api/voice", headers={"origin": ORIGIN}
        ) as ws:
            self.assertEqual(ws.receive_json()["state"], "idle")
            ws.send_json(
                dict(
                    type="start",
                    session="tab",
                    scope=key,
                    language="ur",
                    autoplay=False,
                )
            )
            self.assertEqual(ws.receive_json()["state"], "listening")
            ws.send_json(
                dict(type="typed_text", text="AdMob earnings yesterday", language="ur")
            )
            self.assertEqual(ws.receive_json()["type"], "final_transcript")
            self.assertEqual(ws.receive_json()["state"], "understanding")
            report = ws.receive_json()["report"]
            self.assertEqual(report["identity"], "c@example.invalid")
            self.assertEqual(report["spokenLanguage"], "ur")
            self.assertEqual(ws.receive_json()["state"], "idle")
            ws.send_json({"type": "stop"})
        self.assertEqual(
            self.ask("And last week?", session="tab")["identity"], "c@example.invalid"
        )
        self.assertEqual(
            self.ask("AdMob revenue yesterday", session="different")["slot"], "account"
        )

    def test_cross_site_socket_rejected(self):
        with self.assertRaises(WebSocketDisconnect):
            with self.c.websocket_connect(
                "ws://127.0.0.1:8765/api/voice",
                headers={"origin": "https://example.invalid"},
            ):
                pass

    def test_native_client_not_returned(self):
        self.s.auth.vault.clear()
        self.s.inventory = []
        self.s.auth.start = Mock(return_value="https://accounts.google.com/")
        with (
            patch(
                "agent.setup.choose_desktop_client",
                return_value={
                    "client_id": "test.apps.googleusercontent.com",
                    "client_secret": "synthetic-value",
                },
            ),
            patch("agent.server.webbrowser.open", return_value=True),
        ):
            res = self.c.post("/api/connect", json={})
            self.assertTrue(res.is_success)
            self.assertNotIn(
                "synthetic-value", res.text + self.c.get("/api/accounts").text
            )

    def test_oauth_parallel_states(self):
        oauth = OAuth(Memory(client={"client_id": "fixture"}))
        states = [parse_qs(urlparse(oauth.start()).query)["state"][0] for _ in range(2)]
        self.assertEqual(set(states), set(oauth.pending))

    def test_model_repair_and_date_lock(self):
        answers = iter(
            [
                "bad json",
                json.dumps(
                    dict(
                        tool="ads",
                        metric="spend",
                        period="today",
                        compare="month",
                        language="ur",
                    )
                ),
            ]
        )

        def respond(req):
            self.assertEqual(req.url.path, "/v1/chat/completions")
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": next(answers)}}]},
            )

        with patch.dict(os.environ, {"HF_TOKEN": "test-token"}):
            p = Planner(
                Settings(), httpx.Client(transport=httpx.MockTransport(respond))
            ).plan("How much did we spend yesterday?")
        self.assertEqual((p.period, p.compare, p.language), ("yesterday", "none", "en"))

    def test_explicit_email_and_scope_isolation(self):
        result = self.ask("AdMob earnings yesterday for f@example.invalid")
        self.assertEqual(result["identity"], "f@example.invalid")
        with self.assertRaises(Problem):
            self.ask(
                "AdMob earnings today for f@example.invalid",
                scope=self.s.inventory[1].key,
            )
        self.assertEqual(len(self.read), 1)

    def test_refresh_one_identity_keeps_others(self):
        original = self.s.inventory[:]
        self.s.google.discover = Mock(
            return_value=([original[1]], ["GA4 permission missing"])
        )
        self.s.refresh(original[1].owner)
        self.s.google.discover.assert_called_once_with(original[1].owner)
        self.assertCountEqual(original, self.s.inventory)

    def test_realtime_cannot_be_used_with_arbitrary_comparisons(self):
        with self.assertRaises(ValueError):
            Plan(tool="realtime", metric="users", period="now", compare="week")
