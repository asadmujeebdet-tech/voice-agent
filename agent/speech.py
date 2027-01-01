"""Voice adapters accept short PCM clips. Model downloads are setup-only."""

import io
import json
import os
import threading

import httpx
import wave
from pathlib import Path
from typing import Protocol

from .core import HOME, Problem


class Recognition(Protocol):
    def transcribe(self, data: bytes, language: str) -> dict: ...


class Synthesis(Protocol):
    def speak(self, text: str, language: str) -> bytes: ...


def pcm(data):
    import numpy as np

    try:
        with wave.open(io.BytesIO(data), "rb") as w:
            n = w.getnframes()
            if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (
                16000,
                1,
                2,
            ) or not 3200 <= n <= 960000:
                raise ValueError
            frames = w.readframes(n)
            if len(frames) != n * 2:
                raise ValueError
    except (wave.Error, ValueError, EOFError):
        raise Problem("Use 0.2–60 seconds of mono 16 kHz PCM16 WAV.") from None
    samples = np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768
    if np.abs(samples).max() < 0.001:
        raise Problem(
            "No sound detected. Select the correct input under Settings, check the headset mute switch and Windows microphone access."
        )
    peak = float(np.abs(samples).max())
    if peak < 0.15:
        samples *= min(32.0, 0.5 / peak)
    return samples


class Whisper:
    """Cloud speech recognition through Hugging Face Inference Providers."""

    ENDPOINT = "https://router.huggingface.co/v1/audio/transcriptions"

    def __init__(self, cfg):
        self.cfg = cfg
        self.client = httpx.Client(trust_env=False, timeout=120)
        self.lock = threading.Lock()

    def ready(self):
        return bool(os.getenv("HF_TOKEN", "").strip())

    def transcribe(self, data, language=""):
        if not self.ready():
            raise Problem("Hugging Face token missing. Set HF_TOKEN and restart Voice Agent.")
        pcm(data)  # Validate the browser audio format and reject silence before upload.
        token = os.getenv("HF_TOKEN", "").strip()
        fields = {"model": self.cfg.whisper, "response_format": "json"}
        if language:
            fields["language"] = language
        with self.lock:
            try:
                response = self.client.post(
                    self.ENDPOINT,
                    headers={"Authorization": "Bearer " + token},
                    data=fields,
                    files={"file": ("voice.wav", data, "audio/wav")},
                    timeout=120,
                )
                if response.status_code in (401, 403):
                    raise Problem("Hugging Face rejected the token or speech model permission.")
                if response.status_code in (402, 429):
                    raise Problem("Hugging Face inference credits or rate limit reached.")
                if response.status_code == 404:
                    raise Problem("Whisper is not currently available through your selected Inference Providers.")
                response.raise_for_status()
                result = response.json()
                text = str(result.get("text", "")).strip()
                detected = str(result.get("language") or language or "")
                aliases = {
                    "english": "en", "urdu": "ur", "punjabi": "pa",
                    "hindi": "hi", "arabic": "ar", "german": "de",
                    "spanish": "es", "french": "fr",
                }
                detected = aliases.get(detected.lower(), detected.lower())
                if not detected or len(detected) not in (2, 3):
                    from .planner import detect
                    detected = detect(text)
            except Problem:
                raise
            except (httpx.HTTPError, ValueError, TypeError, KeyError):
                raise Problem("Hugging Face Whisper transcription failed. Check model provider availability and try again.") from None
        if not text:
            raise Problem("No speech detected. Try again closer to the microphone.")
        return {"text": text, "language": detected}


class Piper:
    """Compatibility adapter for cloud Kokoro text-to-speech."""

    ENDPOINT = "https://router.huggingface.co/v1/audio/speech"

    def __init__(self, cfg):
        self.cfg = cfg
        self.client = httpx.Client(trust_env=False, timeout=120)
        self.lock = threading.Lock()

    def available(self):
        # Kokoro-82M is an English TTS model; don't advertise unsupported languages.
        return {"en": self.cfg.tts_voice} if os.getenv("HF_TOKEN", "").strip() else {}

    @staticmethod
    def split_sentences(text):
        import re
        return [x.strip() for x in re.split(r"(?<=[.!?])\s+", text) if x.strip()] or [text]

    def speak_chunks(self, text, language):
        if language != "en":
            raise Problem("Kokoro-82M currently provides English speech only. The answer is available as text.")
        if not os.getenv("HF_TOKEN", "").strip():
            raise Problem("Hugging Face token missing. Set HF_TOKEN and restart Voice Agent.")
        chunks = []
        with self.lock:
            try:
                for sentence in self.split_sentences(text):
                    response = self.client.post(
                        self.ENDPOINT,
                        headers={"Authorization": "Bearer " + os.getenv("HF_TOKEN", "").strip()},
                        json={
                            "model": self.cfg.tts_model,
                            "input": sentence[:800],
                            "voice": self.cfg.tts_voice,
                            "response_format": "wav",
                        },
                        timeout=120,
                    )
                    if response.status_code in (401, 403):
                        raise Problem("Hugging Face rejected the token or Kokoro model permission.")
                    if response.status_code in (402, 429):
                        raise Problem("Hugging Face inference credits or rate limit reached.")
                    if response.status_code == 404:
                        raise Problem("Kokoro is not currently available through your selected Inference Providers.")
                    response.raise_for_status()
                    audio = response.content
                    if not audio.startswith(b"RIFF"):
                        raise Problem("Kokoro returned an unsupported audio format. Check the provider's WAV support.")
                    chunks.append(audio)
            except Problem:
                raise
            except httpx.HTTPError:
                raise Problem("Hugging Face Kokoro speech generation failed. Check provider availability and credits.") from None
        return chunks

    def speak(self, text, language):
        chunks = self.speak_chunks(text, language)
        return chunks[0] if len(chunks) == 1 else self._join_wavs(chunks)

    @staticmethod
    def _join_wavs(chunks):
        """Join PCM WAV frames and emit one valid WAV for the legacy HTTP route."""
        frames = []
        params = None
        for chunk in chunks:
            with wave.open(io.BytesIO(chunk), "rb") as wav:
                current = (
                    wav.getnchannels(),
                    wav.getsampwidth(),
                    wav.getframerate(),
                    wav.getcomptype(),
                )
                if params is not None and current != params:
                    raise Problem("Piper returned incompatible audio chunks.")
                params = current
                frames.append(wav.readframes(wav.getnframes()))
        out = io.BytesIO()
        with wave.open(out, "wb") as wav:
            wav.setnchannels(params[0])
            wav.setsampwidth(params[1])
            wav.setframerate(params[2])
            wav.writeframes(b"".join(frames))
        return out.getvalue()
