import struct
import unittest
from agent.vad import AdaptiveVAD

class VADTests(unittest.TestCase):
    def test_silence_and_speech(self):
        vad=AdaptiveVAD()
        silence=struct.pack("<"+"h"*320, *([0]*320))
        speech=struct.pack("<"+"h"*320, *([1200]*320))
        self.assertFalse(vad.is_speech(silence))
        self.assertTrue(vad.is_speech(speech))

    def test_invalid_frames_are_ignored(self):
        self.assertFalse(AdaptiveVAD().is_speech(b"\x01"))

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
