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

if __name__ == "__main__":
    unittest.main()
