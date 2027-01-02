"""Voice adapters accept short PCM clips. Model downloads are setup-only."""

import io
import json
import threading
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
    def __init__(self, cfg):
        self.cfg = cfg
        self.path = HOME / "models" / cfg.whisper
        self.lock = threading.Lock()
        self.model = None
        # Extra proper nouns (app/property names, aliases) that STT
        # otherwise mangles; set by the server from the inventory.
        self.hotwords = []

    def ready(self):
        return all(
            (self.path / f).is_file()
            for f in ("model.bin", "config.json", "tokenizer.json")
        )

    def _load_model(self):
        if self.model is None:
            from faster_whisper import WhisperModel

            self.model = WhisperModel(
                str(self.path),
                device="cpu",
                compute_type="int8",
                cpu_threads=self.cfg.threads,
                local_files_only=True,
            )
        return self.model

    def warmup(self):
        """Load the local model once in the background, before the first voice turn."""
        if not self.ready():
            return False
        with self.lock:
            self._load_model()
        return True

    def transcribe(self, data, language=""):
        if not self.ready():
            raise Problem("Whisper model missing. Run Models.cmd to enable dictation.")
        with self.lock:
            try:
                samples = pcm(data)
                model = self._load_model()
                hotwords = ", ".join(
                    dict.fromkeys(
                        [
                            "Google Ads",
                            "AdMob",
                            "GA4",
                            "CTR",
                            "CPC",
                            "eCPM",
                            "active users",
                            "sessions",
                            *self.hotwords[:40],
                        ]
                    )
                )[:500]
                segments, info = model.transcribe(
                    samples,
                    beam_size=5,
                    hotwords=hotwords,
                    initial_prompt=(
                        "Marketing analytics question about Google Analytics, "
                        "AdMob or Google Ads: active users, sessions, events, "
                        "earnings, impressions, clicks, eCPM, campaigns, apps."
                    ),
                    vad_filter=True,
                    language=language or None,
                    condition_on_previous_text=False,
                )
                text = " ".join(s.text.strip() for s in segments).strip()
            except Problem:
                raise
            except Exception:
                raise Problem(
                    "Local transcription failed. Check the speech install, model and language."
                ) from None
        if not text:
            raise Problem("No speech detected. Try again closer to the microphone.")
        return {"text": text, "language": info.language}


class Piper:
    def __init__(self, cfg):
        self.cfg = cfg
        self.lock = threading.Lock()
        self.loaded = None
        self.voice = None

    def available(self):
        result = {}
        for path in sorted((HOME / "voices").glob("*.onnx")) + [
            Path(v) for v in self.cfg.voices.values()
        ]:
            try:
                if (
                    path.suffix != ".onnx"
                    or not path.is_file()
                    or not path.stat().st_size
                ):
                    continue
                meta = json.loads(Path(str(path) + ".json").read_text("utf8"))
                lang = meta["language"]["code"].split("_")[0].split("-")[0].lower()
                if meta.get("phoneme_type", "espeak") != "espeak":
                    continue
                result[lang] = path
            except (OSError, KeyError, TypeError, ValueError, AttributeError):
                continue
        return result

    @staticmethod
    def split_sentences(text):
        import re

        return [x.strip() for x in re.split(r"(?<=[.!?۔؟])\s+", text) if x.strip()] or [
            text
        ]

    def speak_chunks(self, text, language):
        """Synthesize independent sentence WAVs for sequential playback."""
        path = self.available().get(language)
        if not path:
            raise Problem("No matching Piper voice. The answer is available as text.")
        with self.lock:
            try:
                from piper_tts import PiperVoice

                if self.loaded != path:
                    self.voice = PiperVoice.load(path, use_cuda=False)
                    self.loaded = path
                chunks = []
                for sentence in self.split_sentences(text):
                    out = io.BytesIO()
                    with wave.open(out, "wb") as f:
                        self.voice.synthesize_wav(sentence, f)
                    chunks.append(out.getvalue())
                return chunks
            except Exception:
                raise Problem(
                    "Piper could not load or use this voice. Text is still available."
                ) from None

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
