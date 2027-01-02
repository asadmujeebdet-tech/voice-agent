import struct
import unittest
from agent.vad import AdaptiveVAD, SileroVAD, _SESSION_CACHE

class VADTests(unittest.TestCase):
    def test_silence_and_speech(self):
        vad=AdaptiveVAD()
        silence=struct.pack("<"+"h"*320, *([0]*320))
        speech=struct.pack("<"+"h"*320, *([1200]*320))
        self.assertFalse(vad.is_speech(silence))
        self.assertTrue(vad.is_speech(speech))

    def test_invalid_frames_are_ignored(self):
        self.assertFalse(AdaptiveVAD().is_speech(b"\x01"))

    def test_silero_uses_any_speech_window_in_frame(self):
        import numpy as np
        from unittest.mock import Mock
        vad = SileroVAD.__new__(SileroVAD)
        vad.np = np
        vad.inputs = {"input", "state", "sr"}
        vad.state = np.zeros((2, 1, 128), dtype=np.float32)
        vad.context = np.zeros((1, 64), dtype=np.float32)
        vad.pending = bytearray()
        vad.fallback = AdaptiveVAD()
        vad.using_silero = True
        probabilities = iter([0.8, 0.1])
        vad.session = Mock()
        vad.session.run.side_effect = lambda *_args, **_kwargs: [np.asarray([next(probabilities)]), vad.state]
        frame = (np.zeros(1024, dtype="<i2")).tobytes()
        self.assertTrue(vad.is_speech(frame))

    def test_silero_session_is_cached_per_model_path(self):
        import sys, tempfile, types
        from pathlib import Path
        from unittest.mock import patch, Mock
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "silero.onnx"
            path.write_bytes(b"model")
            session = Mock()
            session.get_inputs.return_value = [types.SimpleNamespace(name=n) for n in ("input", "state", "sr")]
            runtime = types.SimpleNamespace(InferenceSession=Mock(return_value=session))
            with patch.dict(sys.modules, {"onnxruntime": runtime}):
                _SESSION_CACHE.pop(str(path.resolve()), None)
                first = SileroVAD(path)
                second = SileroVAD(path)
                self.assertIs(first.session, second.session)
                runtime.InferenceSession.assert_called_once()
                self.assertIsNot(first.state, second.state)

    def test_constant_low_noise_adapts_below_speech_threshold(self):
        vad = AdaptiveVAD()
        noise = struct.pack("<" + "h" * 320, *([200] * 320))
        for _ in range(300):
            vad.is_speech(noise)
        self.assertGreater(vad.noise_rms, 70)
        self.assertFalse(vad.is_speech(noise))

    def test_varying_long_speech_does_not_become_noise_floor(self):
        vad = AdaptiveVAD()
        for value in ([900, 1500, 700, 1800, 1100] * 100):
            frame = struct.pack("<" + "h" * 320, *([value] * 320))
            self.assertTrue(vad.is_speech(frame))
        self.assertLess(vad.noise_rms, 100)

if __name__ == "__main__":
    unittest.main()
