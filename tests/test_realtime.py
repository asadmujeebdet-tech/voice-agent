import asyncio
import threading
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from agent.realtime import VoiceSessions


class FakeWebSocket:
    def __init__(self, messages):
        self.headers = {"host": "127.0.0.1:8765", "origin": "http://127.0.0.1:8765"}
        self.cookies = {"va": "session-cookie"}
        self.messages = asyncio.Queue()
        for message in messages:
            self.messages.put_nowait(message)
        self.events = []
        self.closed = None
        self.audio_end_event = asyncio.Event()
        self.listening_started_event = asyncio.Event()
        self.reinterrupted_event = asyncio.Event()

    async def accept(self):
        self.events.append({"type": "accepted"})

    async def receive(self):
        await asyncio.sleep(0)
        return await self.messages.get()

    async def send_json(self, data):
        self.events.append(data)
        if data.get("type") == "audio_end":
            self.audio_end_event.set()
        if data.get("type") == "state" and data.get("state") == "listening":
            self.listening_started_event.set()
        if data.get("type") == "state" and data.get("state") == "listening" and data.get("turn_id", 0) >= 2:
            self.reinterrupted_event.set()

    async def send_bytes(self, data):
        self.events.append({"type": "binary"})

    async def close(self, code=1000):
        self.closed = code


class RealtimeTests(unittest.IsolatedAsyncioTestCase):
    async def test_user_speech_interrupts_after_server_sent_audio_end(self):
        speech = (1000).to_bytes(2, "little", signed=True) * 2048
        silence = bytes(4096)
        ws = FakeWebSocket([
            {"type": "websocket.receive", "text": '{"type":"start"}'},
            {"type": "websocket.receive", "bytes": speech},
            *[{"type": "websocket.receive", "bytes": silence} for _ in range(5)],
        ])

        class STT:
            path = Path(tempfile.gettempdir()) / "voice-agent-test" / "small"
            def transcribe(self, data, language=""):
                return {"text": "What did we spend yesterday?", "language": "en"}

        class TTS:
            def split_sentences(self, text):
                return [text]
            def speak(self, text, language):
                return b"audio"

        service = SimpleNamespace(
            cookie="session-cookie",
            stt=STT(),
            tts=TTS(),
            ask=lambda _request: {"answer": "A report.", "spokenLanguage": "en"},
        )
        task = asyncio.create_task(VoiceSessions().handle(ws, service))
        try:
            await asyncio.wait_for(ws.audio_end_event.wait(), timeout=2)
            audio_start = next(event for event in ws.events if event.get("type") == "audio_start")
            self.assertEqual(audio_start["mime"], "audio/wav")
            await asyncio.sleep(0.05)  # let the answer task finish; browser playback is still active
            await ws.messages.put({"type": "websocket.receive", "bytes": speech})
            await asyncio.sleep(0.05)
            self.assertFalse(ws.reinterrupted_event.is_set())
            await ws.messages.put({"type": "websocket.receive", "bytes": speech})
            await ws.messages.put({"type": "websocket.receive", "bytes": speech})
            await asyncio.wait_for(ws.reinterrupted_event.wait(), timeout=0.5)
        finally:
            await ws.messages.put({"type": "websocket.receive", "text": '{"type":"stop"}'})
            await asyncio.wait_for(task, timeout=2)

    async def test_long_pre_speech_silence_is_not_part_of_turn_limit(self):
        speech = (1000).to_bytes(2, "little", signed=True) * 2048
        silence = bytes(16000)  # 0.5 seconds; more than 60 seconds before speech
        messages = [
            {"type": "websocket.receive", "text": '{"type":"start"}'},
            *[{"type": "websocket.receive", "bytes": silence} for _ in range(121)],
            {"type": "websocket.receive", "bytes": speech},
            *[{"type": "websocket.receive", "bytes": bytes(4096)} for _ in range(5)],
            {"type": "websocket.receive", "text": '{"type":"stop"}'},
        ]
        ws = FakeWebSocket(messages)
        captured = []

        class STT:
            path = Path(tempfile.gettempdir()) / "voice-agent-test" / "small"
            def transcribe(self, data, language=""):
                captured.append(len(data))
                return {"text": "A short voice query", "language": "en"}

        class TTS:
            def split_sentences(self, text):
                return []
            def speak(self, text, language):
                return b""

        service = SimpleNamespace(
            cookie="session-cookie", stt=STT(), tts=TTS(),
            ask=lambda _request: {"answer": "", "spokenLanguage": "en"},
        )
        await VoiceSessions().handle(ws, service)
        self.assertFalse(any(
            event.get("type") == "error" and "60 seconds" in event.get("message", "")
            for event in ws.events
        ))
        self.assertTrue(captured)
        self.assertLess(max(captured), 100000)

    async def test_interrupt_is_received_while_partial_transcription_blocks(self):
        ws = FakeWebSocket([{"type": "websocket.receive", "text": '{"type":"start"}'}])
        started, release = threading.Event(), threading.Event()

        class STT:
            path = Path(tempfile.gettempdir()) / "voice-agent-test" / "small"
            def transcribe(self, data, language=""):
                started.set()
                release.wait(3)
                return {"text": "partial", "language": "en"}

        class TTS:
            def split_sentences(self, text): return []
            def speak(self, text, language): return b""

        service = SimpleNamespace(cookie="session-cookie", stt=STT(), tts=TTS(), ask=lambda _r: {})
        task = asyncio.create_task(VoiceSessions().handle(ws, service))
        try:
            await asyncio.wait_for(ws.listening_started_event.wait(), timeout=1)
            await asyncio.sleep(2.05)
            speech = (1000).to_bytes(2, "little", signed=True) * 2048
            for _ in range(20):
                await ws.messages.put({"type": "websocket.receive", "bytes": speech})
            self.assertTrue(await asyncio.to_thread(started.wait, 1))
            await ws.messages.put({"type": "websocket.receive", "text": '{"type":"interrupt"}'})
            await asyncio.wait_for(ws.reinterrupted_event.wait(), timeout=0.5)
        finally:
            release.set()
            await ws.messages.put({"type": "websocket.receive", "text": '{"type":"stop"}'})
            await asyncio.wait_for(task, timeout=3)

    async def test_interrupt_is_received_while_final_transcription_blocks(self):
        ws = FakeWebSocket([{"type": "websocket.receive", "text": '{"type":"start"}'}])
        started, release = threading.Event(), threading.Event()

        class STT:
            path = Path(tempfile.gettempdir()) / "voice-agent-test" / "small"
            def transcribe(self, data, language=""):
                started.set()
                release.wait(3)
                return {"text": "final", "language": "en"}

        class TTS:
            def split_sentences(self, text): return []
            def speak(self, text, language): return b""

        service = SimpleNamespace(cookie="session-cookie", stt=STT(), tts=TTS(), ask=lambda _r: {})
        task = asyncio.create_task(VoiceSessions().handle(ws, service))
        try:
            await asyncio.wait_for(ws.listening_started_event.wait(), timeout=1)
            speech = (1000).to_bytes(2, "little", signed=True) * 2048
            await ws.messages.put({"type": "websocket.receive", "bytes": speech})
            for _ in range(5):
                await ws.messages.put({"type": "websocket.receive", "bytes": bytes(4096)})
            self.assertTrue(await asyncio.to_thread(started.wait, 1))
            await ws.messages.put({"type": "websocket.receive", "text": '{"type":"interrupt"}'})
            await asyncio.wait_for(ws.reinterrupted_event.wait(), timeout=0.5)
        finally:
            release.set()
            await ws.messages.put({"type": "websocket.receive", "text": '{"type":"stop"}'})
            await asyncio.wait_for(task, timeout=3)

    async def test_user_speech_interrupts_pending_answer_turn(self):
        speech = (1000).to_bytes(2, "little", signed=True) * 2048
        silence = bytes(4096)
        messages = [
            {"type": "websocket.receive", "text": '{"type":"start"}'},
            {"type": "websocket.receive", "bytes": speech},
            *[{"type": "websocket.receive", "bytes": silence} for _ in range(5)],
            {"type": "websocket.receive", "bytes": speech},
            {"type": "websocket.receive", "bytes": speech},
            {"type": "websocket.receive", "bytes": speech},
            {"type": "websocket.receive", "text": '{"type":"stop"}'},
        ]
        ws = FakeWebSocket(messages)
        release = threading.Event()

        class STT:
            path = Path(tempfile.gettempdir()) / "voice-agent-test" / "small"

            def transcribe(self, data, language=""):
                return {"text": "What did we spend yesterday?", "language": "en"}

        class TTS:
            def split_sentences(self, text):
                return [text]

            def speak(self, text, language):
                return b"unused"

        def ask(_request):
            release.wait(2)
            return {"answer": "A report.", "spokenLanguage": "en"}

        service = SimpleNamespace(
            cookie="session-cookie",
            stt=STT(),
            tts=TTS(),
            ask=ask,
        )
        try:
            await VoiceSessions().handle(ws, service)
        finally:
            release.set()

        states = [
            event for event in ws.events
            if event.get("type") == "state" and event.get("state") == "listening"
        ]
        self.assertTrue(states)
        self.assertGreaterEqual(states[-1]["turn_id"], 2)
        self.assertFalse(any(event.get("type") == "report" for event in ws.events))

    async def test_initial_digital_silence_warns_once_but_nonzero_input_does_not(self):
        start = {"type": "websocket.receive", "text": '{"type":"start"}'}
        stop = {"type": "websocket.receive", "text": '{"type":"stop"}'}
        silent_frame = bytes(4096)
        signal_frame = b"\\x01\\x00" * 2048

        class STT:
            path = Path(tempfile.gettempdir()) / "voice-agent-test" / "small"

            def transcribe(self, data, language=""):
                return {"text": "", "language": "en"}

        class TTS:
            def split_sentences(self, text):
                return []

            def speak(self, text, language):
                return b""

        service = SimpleNamespace(
            cookie="session-cookie",
            stt=STT(),
            tts=TTS(),
            ask=lambda _request: {},
        )

        silent_ws = FakeWebSocket([
            start,
            *[{"type": "websocket.receive", "bytes": silent_frame} for _ in range(17)],
            stop,
        ])
        await VoiceSessions().handle(silent_ws, service)
        warnings = [event for event in silent_ws.events if event.get("type") == "audio_warning"]
        self.assertEqual(len(warnings), 1)
        self.assertIn("digital silence", warnings[0]["message"])

        signal_ws = FakeWebSocket([
            start,
            *[{"type": "websocket.receive", "bytes": signal_frame} for _ in range(17)],
            stop,
        ])
        await VoiceSessions().handle(signal_ws, service)
        self.assertFalse(any(event.get("type") == "audio_warning" for event in signal_ws.events))



if __name__ == "__main__":
    unittest.main()
