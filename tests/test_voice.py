import io
import numpy
import json
import struct
import sys
import tempfile
import types
import wave
from pathlib import Path
from unittest import TestCase, mock

from agent.core import Problem, Settings
from agent.speech import Piper, Whisper, pcm


class Audio(TestCase):
    @staticmethod
    def wav(value):
        data = io.BytesIO()
        with wave.open(data, "wb") as f:
            f.setparams((1, 2, 16000, 0, "NONE", ""))
            f.writeframes(struct.pack("<h", value) * 8000)
        return data.getvalue()

    def test_wav_validation(self):
        audio = self.wav(1200)
        self.assertEqual(len(pcm(audio)), 8000)
        for bad in (self.wav(0), self.wav(333)[:-5], b"bad"):
            with self.assertRaises(Problem):
                pcm(bad)

    def test_local_whisper_transcription(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            model_dir = home / "models" / "small"
            model_dir.mkdir(parents=True)
            for name in ("model.bin", "config.json", "tokenizer.json"):
                (model_dir / name).write_text("local", encoding="utf-8")

            class FakeWhisperModel:
                def __init__(self, model_path, **kwargs):
                    self.model_path = model_path
                    self.kwargs = kwargs

                def transcribe(self, samples, **kwargs):
                    segment = types.SimpleNamespace(text=" Hello ")
                    info = types.SimpleNamespace(language="en")
                    return iter([segment]), info

            fake_module = types.SimpleNamespace(WhisperModel=FakeWhisperModel)
            with mock.patch("agent.speech.HOME", home), mock.patch.dict(
                sys.modules, {"faster_whisper": fake_module}
            ):
                engine = Whisper(Settings())
                self.assertTrue(engine.warmup())
                warmed_model = engine.model
                result = engine.transcribe(self.wav(1400))
                self.assertEqual(result, {"text": "Hello", "language": "en"})
                self.assertIs(engine.model, warmed_model)
                self.assertEqual(engine.model.kwargs["device"], "cpu")
                self.assertEqual(engine.model.kwargs["compute_type"], "int8")

    def test_piper_detects_installed_local_voices(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            voices = home / "voices"
            voices.mkdir()
            voice = voices / "en_US-test-medium.onnx"
            voice.write_bytes(b"local voice model")
            metadata = {
                "language": {"code": "en_US"},
                "phoneme_type": "espeak",
            }
            Path(str(voice) + ".json").write_text(
                json.dumps(metadata), encoding="utf-8"
            )

            with mock.patch("agent.speech.HOME", home):
                engine = Piper(Settings())
                self.assertEqual(list(engine.available()), ["en"])
                with self.assertRaises(Problem):
                    engine.speak("hello", "ur")
