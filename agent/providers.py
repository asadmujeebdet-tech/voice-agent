"""LLM providers behind one contract.

Today: local Ollama (qwen3:4b). Later, after approval: any
OpenAI-compatible paid API (OpenAI, Gemini's OpenAI-compatible
endpoint, etc.) by setting provider="openai_compatible" in config and
the key in the VOICE_AGENT_API_KEY environment variable. The key is
never read from config.json, never logged, and never sent anywhere
except the configured API base URL.

Both providers expose:
  status() -> "Ready" | "Model missing" | "Offline" | ...
  warmup() -> str
  chat(messages, schema=None, temperature=0, num_predict=..., num_ctx=...)
      -> assistant message content (str, JSON when schema given)

The planner/conversation layers only ever see this contract, so
switching providers cannot change validation, routing or the
deterministic reporting readers.
"""

import json
import os

import httpx

from .core import Problem

OLLAMA_LOCAL = "http://127.0.0.1:11434/api"


class OllamaProvider:
    name = "ollama"

    def __init__(self, cfg, client=None):
        self.cfg = cfg
        self.client = client or httpx.Client(trust_env=False, timeout=120)

    def status(self):
        try:
            models = (
                self.client.get(OLLAMA_LOCAL + "/tags", timeout=2)
                .raise_for_status()
                .json()["models"]
            )
            for m in models:
                if m["name"] in [self.cfg.model, self.cfg.model + ":latest"]:
                    if m.get("remote_host") or m.get("remote_model"):
                        return "Remote models blocked"
                    return "Ready"
            return "Model missing"
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return "Offline"

    def warmup(self):
        if self.status() != "Ready":
            return "Unavailable"
        try:
            self.client.post(
                OLLAMA_LOCAL + "/generate",
                json={
                    "model": self.cfg.model,
                    "prompt": "Reply with the single word READY.",
                    "stream": False,
                    "keep_alive": -1,
                    "options": {
                        "temperature": 0,
                        "num_predict": 3,
                        "num_thread": self.cfg.threads,
                    },
                },
                timeout=60,
            ).raise_for_status()
            return "Warmed"
        except httpx.HTTPError:
            return "Warmup failed"

    def chat(self, messages, schema=None, temperature=0, num_predict=420, num_ctx=4096):
        payload = {
            "model": self.cfg.model,
            "stream": False,
            "think": False,
            "keep_alive": -1,
            "messages": messages,
            "options": {
                "temperature": temperature,
                "num_predict": num_predict,
                "num_ctx": num_ctx,
                "num_thread": self.cfg.threads,
            },
        }
        if schema is not None:
            payload["format"] = schema
        response = self.client.post(OLLAMA_LOCAL + "/chat", json=payload)
        if getattr(response, "status_code", 200) == 400 and schema is not None:
            # Older Ollama builds: fall back to plain JSON mode.
            payload["format"] = "json"
            response = self.client.post(OLLAMA_LOCAL + "/chat", json=payload)
        response.raise_for_status()
        return response.json()["message"]["content"]


    def chat_stream(self, messages, temperature=0.15, num_predict=320, num_ctx=8192):
        """Yield tokens as Ollama generates them."""
        payload = {
            "model": self.cfg.model,
            "stream": True,
            "think": False,
            "keep_alive": -1,
            "messages": messages,
            "options": {
                "temperature": temperature,
                "num_predict": num_predict,
                "num_ctx": num_ctx,
                "num_thread": self.cfg.threads,
            },
        }
        with self.client.stream(
            "POST", OLLAMA_LOCAL + "/chat", json=payload
        ) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if not line:
                    continue
                try:
                    chunk = json.loads(line)
                except ValueError:
                    continue
                token = chunk.get("message", {}).get("content", "")
                if token:
                    yield token
                if chunk.get("done"):
                    break


class OpenAICompatibleProvider:
    """Paid API provider. Key from environment only."""

    name = "openai_compatible"

    def __init__(self, cfg, client=None):
        self.cfg = cfg
        self.client = client or httpx.Client(trust_env=False, timeout=120)
        self.base = (getattr(cfg, "api_base_url", "") or "").rstrip("/")
        self.model = getattr(cfg, "api_model", "") or ""

    def _key(self):
        return os.environ.get("VOICE_AGENT_API_KEY", "")

    def status(self):
        if not self.base or not self.model:
            return "API not configured"
        if not self._key():
            return "API key missing"
        return "Ready"

    def warmup(self):
        return "Ready" if self.status() == "Ready" else "Unavailable"

    def chat(self, messages, schema=None, temperature=0, num_predict=420, num_ctx=4096):
        if self.status() != "Ready":
            raise Problem(
                "Paid API is not configured. Set api_base_url and api_model "
                "in config and VOICE_AGENT_API_KEY in the environment, or "
                "switch provider back to ollama."
            )
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": num_predict,
        }
        if schema is not None:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "voice_agent_reply",
                    "strict": False,
                    "schema": schema,
                },
            }
        response = self.client.post(
            self.base + "/chat/completions",
            json=payload,
            headers={"Authorization": "Bearer " + self._key()},
        )
        if getattr(response, "status_code", 200) == 400 and schema is not None:
            payload["response_format"] = {"type": "json_object"}
            response = self.client.post(
                self.base + "/chat/completions",
                json=payload,
                headers={"Authorization": "Bearer " + self._key()},
            )
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]


    def chat_stream(self, messages, temperature=0.15, num_predict=320, num_ctx=8192):
        """Yield tokens from an OpenAI-compatible streaming endpoint."""
        if self.status() != "Ready":
            raise Problem("Paid API is not configured for streaming.")
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": num_predict,
            "stream": True,
        }
        with self.client.stream(
            "POST",
            self.base + "/chat/completions",
            json=payload,
            headers={"Authorization": "Bearer " + self._key()},
        ) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if not line or not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    chunk = json.loads(data)
                    token = chunk["choices"][0]["delta"].get("content", "")
                except (ValueError, KeyError, IndexError, TypeError):
                    continue
                if token:
                    yield token


def make_provider(cfg, client=None):
    provider = getattr(cfg, "provider", "ollama")
    if provider == "openai_compatible":
        return OpenAICompatibleProvider(cfg, client=client)
    return OllamaProvider(cfg, client=client)


def _sentence_stream(token_iter):
    """Yield complete sentences from a token stream for TTS playback.

    Speech can start on the first sentence while the model is still
    generating the rest — the main perceived-latency win.
    """
    import re

    buffer = ""
    for token in token_iter:
        buffer += token
        while True:
            match = re.search(r"[.!?۔؟]\s+", buffer)
            if not match:
                break
            sentence, buffer = buffer[: match.end()].strip(), buffer[match.end():]
            if sentence:
                yield sentence
    if buffer.strip():
        yield buffer.strip()
