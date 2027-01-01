"""Optional Silero ONNX VAD with a deterministic adaptive-energy fallback."""

import math
import struct
from pathlib import Path


class AdaptiveVAD:
    def __init__(self, initial_floor=38.0, multiplier=2.8, minimum=85.0):
        self.noise_rms = float(initial_floor)
        self.multiplier = float(multiplier)
        self.minimum = float(minimum)
        self.speech_frames = 0

    def is_speech(self, frame):
        if not frame or len(frame) % 2:
            return False
        samples = struct.unpack("<" + "h" * (len(frame) // 2), frame)
        rms = math.sqrt(sum(x * x for x in samples) / len(samples))
        active = rms >= max(self.minimum, self.noise_rms * self.multiplier)
        if not active:
            self.noise_rms = 0.96 * self.noise_rms + 0.04 * min(rms, 1200.0)
        else:
            self.speech_frames += 1
        return active


class SileroVAD:
    """Stateful 16 kHz Silero VAD. Model is downloaded by Models.cmd."""

    def __init__(self, model_path):
        import numpy as np
        import onnxruntime as ort

        self.np = np
        self.session = ort.InferenceSession(
            str(model_path), providers=["CPUExecutionProvider"]
        )
        self.inputs = {x.name for x in self.session.get_inputs()}
        self.state = np.zeros((2, 1, 128), dtype=np.float32)
        self.context = np.zeros((1, 64), dtype=np.float32)
        self.pending = bytearray()
        self.fallback = AdaptiveVAD()
        self.using_silero = all(x in self.inputs for x in ("input", "state", "sr"))

    def is_speech(self, frame):
        if not self.using_silero:
            return self.fallback.is_speech(frame)
        self.pending.extend(frame)
        result = False
        while len(self.pending) >= 1024:
            raw = bytes(self.pending[:1024])
            del self.pending[:1024]
            audio = (
                self.np.frombuffer(raw, dtype="<i2").astype(self.np.float32) / 32768.0
            )
            window = audio.reshape(1, -1)
            model_input = self.np.concatenate((self.context, window), axis=1)
            inputs = {
                "input": model_input,
                "state": self.state,
                "sr": self.np.asarray([16000], dtype=self.np.int64),
            }
            try:
                out = self.session.run(None, inputs)
                probability = float(self.np.asarray(out[0]).reshape(-1)[0])
                if len(out) > 1:
                    self.state = out[1]
                self.context = model_input[:, -64:]
                result = probability >= 0.5
            except Exception:
                self.using_silero = False
                self.pending.clear()
                return self.fallback.is_speech(frame)
        return result


def create_vad(model_path):
    if model_path:
        path = Path(model_path)
    else:
        path = None
    if path and path.is_file():
        try:
            return SileroVAD(path)
        except Exception:
            pass
    return AdaptiveVAD()
