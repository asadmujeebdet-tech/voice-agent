"""Phase 2: counter-questions and LLM provider abstraction."""

import json
import os
import unittest
from unittest.mock import patch

import httpx

from agent.conversation import counter_question
from agent.core import Resource, Settings
from agent.providers import OpenAICompatibleProvider, make_provider


def resource(source, name, rid="123"):
    return Resource(
        owner="a",
        source=source,
        id=rid,
        name=name,
        zone="Asia/Karachi",
        currency="USD",
    )


class CounterQuestions(unittest.TestCase):
    def setUp(self):
        self.resources = [
            resource("ga4", "voice-translator-5067c"),
            resource("admob", "GPS Maps", "pub-1234567890123456"),
            resource("ads", "Campaigns", "456"),
        ]

    def test_vague_app_question_asks_which_app_and_metric(self):
        cq = counter_question(
            "How is the app doing?",
            self.resources,
            {"voice changer": "voice-translator-5067c"},
        )
        self.assertIsNotNone(cq)
        self.assertEqual(cq["slot"], "metric")
        labels = [c["label"] for c in cq["choices"]]
        self.assertIn("Voice Changer · users", labels)
        self.assertIn("Voice Changer · earnings", labels)

    def test_revenue_without_source_or_period_asks(self):
        cq = counter_question("AdMob revenue?", self.resources)
        # Source is explicit here, so no counter-question.
        self.assertIsNone(cq)
        cq = counter_question("What is the revenue?", self.resources)
        self.assertIsNotNone(cq)
        self.assertEqual(cq["slot"], "source")
        self.assertTrue(any("AdMob" in c["label"] for c in cq["choices"]))
        self.assertTrue(any("GA4" in c["label"] for c in cq["choices"]))

    def test_specific_question_not_interrupted(self):
        self.assertIsNone(
            counter_question(
                "Active users in Voice Changer in 2024", self.resources
            )
        )


class Providers(unittest.TestCase):
    def test_default_provider_is_ollama(self):
        provider = make_provider(Settings())
        self.assertEqual(provider.name, "ollama")

    def test_paid_provider_needs_env_key(self):
        cfg = Settings(
            provider="openai_compatible",
            api_base_url="https://api.example.com/v1",
            api_model="example-model",
        )
        with patch.dict(os.environ, {}, clear=True):
            provider = OpenAICompatibleProvider(cfg)
            self.assertEqual(provider.status(), "API key missing")

    def test_paid_provider_chat_contract(self):
        captured = {}

        def handler(req):
            captured["url"] = str(req.url)
            captured["auth"] = req.headers.get("authorization")
            captured.update(json.loads(req.content))
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {"message": {"content": '{"answer": "Ready."}'}}
                    ]
                },
            )

        cfg = Settings(
            provider="openai_compatible",
            api_base_url="https://api.example.com/v1",
            api_model="example-model",
        )
        with patch.dict(os.environ, {"VOICE_AGENT_API_KEY": "test-key"}):
            provider = OpenAICompatibleProvider(
                cfg,
                client=httpx.Client(transport=httpx.MockTransport(handler)),
            )
            self.assertEqual(provider.status(), "Ready")
            content = provider.chat(
                [{"role": "user", "content": "hi"}],
                schema={"type": "object"},
            )
        self.assertEqual(json.loads(content)["answer"], "Ready.")
        self.assertTrue(captured["url"].endswith("/chat/completions"))
        self.assertEqual(captured["auth"], "Bearer test-key")
        self.assertEqual(captured["model"], "example-model")


if __name__ == "__main__":
    unittest.main()
