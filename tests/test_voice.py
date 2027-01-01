import io
import struct
import tempfile
import wave
from pathlib import Path
from unittest import TestCase, mock

from agent.core import Problem, Settings
from agent.speech import Piper, Whisper, pcm


class Audio(TestCase):
    def test_wav(self):
        def wav(v):
            data = io.BytesIO()
            with wave.open(data, "wb") as f:
                f.setparams((1, 2, 16000, 0, "NONE", ""))
                f.writeframes(struct.pack("<h", v) * 8000)
            return data.getvalue()

        self.assertEqual(len(pcm(wav(1200))), 8000)
        for b in (wav(0), wav(333)[:-5], b"bad"):
            with self.assertRaises(Problem):
                pcm(b)
        with mock.patch.object(Whisper, "ready", return_value=True):
            engine = Whisper(Settings())
            engine.model = mock.Mock()
            engine.model.transcribe.return_value = (
                [mock.Mock(text="Hello")],
                mock.Mock(language="en"),
            )
            self.assertEqual(engine.transcribe(wav(1400))["text"], "Hello")

    def test_fallback(self):
        with (
            tempfile.TemporaryDirectory() as d,
            mock.patch("agent.speech.HOME", Path(d)),
        ):
            f = Path(d) / "en.onnx"
            f.write_bytes(b"fixture")
            Path(str(f) + ".json").write_text('{"language":{"code":"en_US"}}')
            engine = Piper(Settings(voices={"ur": str(f)}))
            self.assertEqual(list(engine.available()), ["en"])
            with self.assertRaises(Problem):
                engine.speak("hello", "ur")
