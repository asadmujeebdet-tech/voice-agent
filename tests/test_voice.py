import io
import struct
import wave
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

    def test_wav(self):
        audio = self.wav(1200)
        self.assertEqual(len(pcm(audio)), 8000)
        for bad in (self.wav(0), self.wav(333)[:-5], b"bad"):
            with self.assertRaises(Problem):
                pcm(bad)

        with mock.patch.dict("os.environ", {"HF_TOKEN": "test-token"}):
            engine = Whisper(Settings())
            response = mock.Mock()
            response.status_code = 200
            response.json.return_value = {"text": "Hello", "language": "english"}
            response.raise_for_status.return_value = None
            engine.client.post = mock.Mock(return_value=response)
            result = engine.transcribe(self.wav(1400))
            self.assertEqual(result, {"text": "Hello", "language": "en"})
            self.assertEqual(
                engine.client.post.call_args.args[0],
                Whisper.ENDPOINT,
            )

    def test_kokoro_language_support(self):
        with mock.patch.dict("os.environ", {"HF_TOKEN": "test-token"}):
            engine = Piper(Settings())
            self.assertEqual(list(engine.available()), ["en"])
            with self.assertRaises(Problem):
                engine.speak("hello", "ur")
