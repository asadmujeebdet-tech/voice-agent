"""Authenticated, duplex local WebSocket voice turn controller.

Audio frames are mono 16 kHz PCM16. Whisper partials are rolling-window
transcriptions; final transcription is produced at the end of each user turn.
"""

import asyncio
import io
import json
import time
import wave
import uuid

from starlette.websockets import WebSocket, WebSocketDisconnect

from .core import HOME, ORIGIN, Problem
from .vad import create_vad


class VoiceSessions:
    MAX_SESSION_SECONDS = 900
    MAX_IDLE_SECONDS = 120
    MAX_FRAME_BYTES = 16_384
    MAX_TURN_BYTES = 16_000 * 2 * 60
    PRE_ROLL_BYTES = 16_000 * 2 // 4

    def __init__(self):
        self.lock = asyncio.Lock()
        self.active = False

    async def handle(self, ws: WebSocket, service):
        host = ws.headers.get("host", "")
        origin = ws.headers.get("origin", "")
        cookie = ws.cookies.get("va", "")
        import hmac

        expected_host = ORIGIN.split("//", 1)[1]
        if (
            host != expected_host
            or origin != ORIGIN
            or not hmac.compare_digest(cookie.encode(), service.cookie.encode())
        ):
            await ws.close(code=1008)
            return

        async with self.lock:
            if self.active:
                await ws.close(code=1013)
                return
            self.active = True

        turn = 0
        session_id = uuid.uuid4().hex
        scope = ""
        preferred = ""
        autoplay = True
        started = time.monotonic()
        pcm = bytearray()
        interim = bytearray()
        pre_roll = bytearray()
        spoken_bytes = 0
        silence = 0.0
        speaking = False
        assistant_active = False
        playback_active = False
        answer_task = None
        answer_turn = None
        last_partial = 0.0
        vad_path = HOME / "models" / "silero_vad.onnx"
        vad = create_vad(vad_path)
        barge_buffer = bytearray()
        barge_speech_bytes = 0
        barge_silence = 0.0
        cancelled = set()
        transcription_tasks = set()
        final_pending_turn = None
        # Diagnose the most common "agent cannot hear me" failure without
        # confusing ordinary quiet pauses with microphone permission failures.
        mic_checked_seconds = 0.0
        mic_signal_seen = False
        mic_warning_sent = False

        def remember_cancelled(value):
            cancelled.add(value)
            if len(cancelled) > 256:
                cancelled.clear()
                cancelled.add(value)

        async def cancel_answer():
            nonlocal answer_task, answer_turn, assistant_active, playback_active
            if answer_task and not answer_task.done():
                if answer_turn is not None:
                    remember_cancelled(answer_turn)
                answer_task.cancel()
                await asyncio.gather(answer_task, return_exceptions=True)
            answer_task = None
            answer_turn = None
            assistant_active = False
            playback_active = False

        async def launch_answer(question, language, current_turn):
            nonlocal answer_task, answer_turn, assistant_active, playback_active
            await cancel_answer()
            answer_turn = current_turn
            assistant_active = True
            playback_active = False

            async def run_answer():
                nonlocal assistant_active, playback_active
                sent_audio = False
                try:
                    sent_audio = await self._answer(
                        ws,
                        service,
                        question,
                        language,
                        current_turn,
                        cancelled,
                        session_id,
                        scope,
                        autoplay,
                    )
                finally:
                    if answer_turn == current_turn:
                        assistant_active = False
                        playback_active = sent_audio

            answer_task = asyncio.create_task(run_answer())

        async def transcribe(raw):
            audio_buf = io.BytesIO()
            with wave.open(audio_buf, "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(16000)
                wav.writeframes(raw)
            started = time.perf_counter()
            try:
                return await asyncio.to_thread(
                    service.stt.transcribe, audio_buf.getvalue(), preferred
                )
            finally:
                if hasattr(service, "record_timing"):
                    service.record_timing(
                        "speech_to_text", (time.perf_counter() - started) * 1000
                    )

        async def partial_transcription(sample, partial_turn):
            try:
                partial = await transcribe(sample)
                partial_text = partial.get("text", "").strip()
                if (
                    partial_text
                    and partial_turn == turn
                    and partial_turn not in cancelled
                    and speaking
                    and final_pending_turn != turn
                ):
                    await ws.send_json(
                        {
                            "type": "partial_transcript",
                            "text": partial_text,
                            "turn_id": partial_turn,
                        }
                    )
            except asyncio.CancelledError:
                raise
            except Exception:
                pass

        async def final_transcription(raw, current_turn):
            nonlocal final_pending_turn
            try:
                transcript = await transcribe(raw)
                if current_turn != turn or current_turn in cancelled:
                    return
                question = transcript.get("text", "").strip()
                await ws.send_json(
                    {
                        "type": "final_transcript",
                        "text": question,
                        "turn_id": current_turn,
                    }
                )
                if question and current_turn == turn and current_turn not in cancelled:
                    await launch_answer(
                        question,
                        preferred or transcript.get("language", ""),
                        current_turn,
                    )
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                if current_turn == turn and current_turn not in cancelled:
                    await ws.send_json(
                        {
                            "type": "error",
                            "message": str(exc)
                            if isinstance(exc, Problem)
                            else "Speech recognition failed. Try again or type your question.",
                            "turn_id": current_turn,
                        }
                    )
            finally:
                if final_pending_turn == current_turn:
                    final_pending_turn = None

        def track_transcription(task):
            transcription_tasks.add(task)
            task.add_done_callback(transcription_tasks.discard)

        try:
            await ws.accept()
            await ws.send_json({"type": "state", "state": "idle", "turn_id": turn})

            while time.monotonic() - started < self.MAX_SESSION_SECONDS:
                try:
                    msg = await asyncio.wait_for(
                        ws.receive(), timeout=self.MAX_IDLE_SECONDS
                    )
                except asyncio.TimeoutError:
                    break

                if msg["type"] == "websocket.disconnect":
                    break

                if msg.get("text"):
                    if len(msg["text"].encode("utf-8")) > 4096:
                        await ws.close(code=1009)
                        break
                    try:
                        data = json.loads(msg["text"])
                    except (TypeError, ValueError):
                        await ws.send_json(
                            {
                                "type": "error",
                                "message": "Invalid voice message.",
                                "turn_id": turn,
                            }
                        )
                        continue
                    if not isinstance(data, dict):
                        continue
                    kind = data.get("type")

                    if kind == "stop":
                        break

                    if kind == "playback_done":
                        playback_active = False
                        continue

                    if kind == "interrupt":
                        if final_pending_turn == turn:
                            remember_cancelled(turn)
                            final_pending_turn = None
                        await cancel_answer()
                        remember_cancelled(turn)
                        turn += 1
                        pcm.clear()
                        interim.clear()
                        pre_roll.clear()
                        spoken_bytes = 0
                        silence = 0.0
                        speaking = False
                        vad = create_vad(vad_path)
                        barge_buffer.clear()
                        barge_speech_bytes = 0
                        barge_silence = 0.0
                        last_partial = time.monotonic()
                        await ws.send_json(
                            {"type": "state", "state": "listening", "turn_id": turn}
                        )
                        continue

                    if kind == "start":
                        from .server import Ask

                        try:
                            opts = Ask(
                                scope=data.get("scope", ""),
                                session=data.get("session", session_id),
                                language=data.get("language", ""),
                            )
                        except ValueError:
                            await ws.close(code=1008)
                            break
                        session_id, scope, preferred = (
                            opts.session,
                            opts.scope,
                            opts.language,
                        )
                        autoplay = data.get("autoplay", True) is True
                        if final_pending_turn == turn:
                            remember_cancelled(turn)
                            final_pending_turn = None
                        await cancel_answer()
                        turn += 1
                        pcm.clear()
                        interim.clear()
                        silence = 0.0
                        speaking = False
                        vad = create_vad(vad_path)
                        barge_buffer.clear()
                        barge_speech_bytes = 0
                        barge_silence = 0.0
                        last_partial = time.monotonic()
                        await ws.send_json(
                            {"type": "state", "state": "listening", "turn_id": turn}
                        )
                        continue

                    if kind == "typed_text":
                        await cancel_answer()
                        turn += 1
                        question = str(data.get("text", ""))[:1200].strip()
                        if question:
                            await ws.send_json(
                                {
                                    "type": "final_transcript",
                                    "text": question,
                                    "turn_id": turn,
                                }
                            )
                            await launch_answer(
                                question, str(data.get("language", "")), turn
                            )
                        continue

                    if kind == "choice":
                        await cancel_answer()
                        turn += 1
                        choice = str(data.get("value", ""))[:300]
                        if choice:
                            await launch_answer(
                                choice, str(data.get("language", "")), turn
                            )
                        continue
                    continue

                frame = msg.get("bytes")
                if frame is None:
                    continue
                if len(frame) > self.MAX_FRAME_BYTES or len(frame) % 2:
                    await ws.send_json(
                        {
                            "type": "error",
                            "message": "Invalid or oversized audio frame.",
                            "turn_id": turn,
                        }
                    )
                    continue

                if mic_checked_seconds < 2.0 and not mic_warning_sent:
                    mic_checked_seconds += len(frame) / 32000
                    mic_signal_seen = mic_signal_seen or any(frame)
                    if mic_checked_seconds >= 2.0 and not mic_signal_seen:
                        mic_warning_sent = True
                        await ws.send_json(
                            {
                                "type": "audio_warning",
                                "message": (
                                    "Your microphone is sending digital silence. "
                                    "Check Windows microphone privacy permissions, "
                                    "the selected input device and the headset mute switch."
                                ),
                                "turn_id": turn,
                            }
                        )

                active = vad.is_speech(frame)
                answer_in_progress = (
                    assistant_active or playback_active or final_pending_turn == turn
                )
                if answer_in_progress:
                    # Ignore isolated clicks/noise. Require ~280 ms of detected
                    # speech, retaining every candidate frame so the first word
                    # is included when the answer is interrupted.
                    if active:
                        barge_buffer.extend(frame)
                        barge_speech_bytes += len(frame)
                        barge_silence = 0.0
                    elif barge_buffer:
                        barge_buffer.extend(frame)
                        barge_silence += len(frame) / 32000
                    if barge_speech_bytes >= int(32000 * 0.28):
                        if final_pending_turn == turn:
                            remember_cancelled(turn)
                            final_pending_turn = None
                        await cancel_answer()
                        turn += 1
                        pcm.clear()
                        interim.clear()
                        pre_roll.clear()
                        pcm.extend(barge_buffer)
                        interim.extend(barge_buffer)
                        spoken_bytes = barge_speech_bytes
                        silence = 0.0
                        speaking = True
                        vad = create_vad(vad_path)
                        barge_buffer.clear()
                        barge_speech_bytes = 0
                        barge_silence = 0.0
                        await ws.send_json(
                            {"type": "state", "state": "listening", "turn_id": turn}
                        )
                        continue
                    if barge_silence >= 0.18 or len(barge_buffer) > 16000 * 2:
                        barge_buffer.clear()
                        barge_speech_bytes = 0
                        barge_silence = 0.0
                    continue
                barge_buffer.clear()
                barge_speech_bytes = 0
                barge_silence = 0.0

                # Keep only 250 ms before speech starts. Pre-speech silence does
                # not consume the 60-second spoken-turn budget.
                if not speaking and not active:
                    pre_roll.extend(frame)
                    if len(pre_roll) > self.PRE_ROLL_BYTES:
                        del pre_roll[: -self.PRE_ROLL_BYTES]
                    continue

                if not speaking and active:
                    if (
                        final_pending_turn is None
                        and answer_turn == turn
                        and not assistant_active
                    ):
                        turn += 1
                        await ws.send_json(
                            {"type": "state", "state": "listening", "turn_id": turn}
                        )
                    pcm.extend(pre_roll)
                    pre_roll.clear()
                    pcm.extend(frame)
                    spoken_bytes = len(frame)
                    speaking = True
                    silence = 0.0
                else:
                    pcm.extend(frame)
                    if active:
                        spoken_bytes += len(frame)
                        silence = 0.0
                    else:
                        silence += len(frame) / 32000

                if len(pcm) > self.MAX_TURN_BYTES:
                    await ws.send_json(
                        {
                            "type": "error",
                            "message": "Voice turn exceeded 60 seconds. Please try a shorter question.",
                            "turn_id": turn,
                        }
                    )
                    pcm.clear()
                    interim.clear()
                    pre_roll.clear()
                    spoken_bytes = 0
                    speaking = False
                    silence = 0.0
                    vad = create_vad(vad_path)
                    continue

                if active:
                    interim.extend(frame)
                    if len(interim) > 16_000 * 2 * 5:
                        del interim[: -16_000 * 2 * 5]

                if (
                    speaking
                    and not transcription_tasks
                    and len(interim) >= 16_000 * 2 * 1.2
                    and time.monotonic() - last_partial >= 2.0
                ):
                    sample = bytes(interim)
                    partial_turn = turn
                    last_partial = time.monotonic()
                    track_transcription(
                        asyncio.create_task(partial_transcription(sample, partial_turn))
                    )

                if speaking and silence >= 0.6:
                    current = turn
                    await ws.send_json(
                        {"type": "state", "state": "understanding", "turn_id": current}
                    )
                    raw = bytes(pcm)
                    pcm.clear()
                    interim.clear()
                    pre_roll.clear()
                    spoken_bytes = 0
                    silence = 0.0
                    speaking = False
                    final_pending_turn = current
                    track_transcription(
                        asyncio.create_task(final_transcription(raw, current))
                    )

            await cancel_answer()
            for task in tuple(transcription_tasks):
                task.cancel()
            if transcription_tasks:
                await asyncio.gather(*transcription_tasks, return_exceptions=True)
            await ws.close(code=1000)
        except WebSocketDisconnect:
            await cancel_answer()
            for task in tuple(transcription_tasks):
                task.cancel()
            if transcription_tasks:
                await asyncio.gather(*transcription_tasks, return_exceptions=True)
        except Exception:
            await cancel_answer()
            for task in tuple(transcription_tasks):
                task.cancel()
            if transcription_tasks:
                await asyncio.gather(*transcription_tasks, return_exceptions=True)
            try:
                await ws.close(code=1011)
            except Exception:
                pass
        finally:
            async with self.lock:
                self.active = False

    async def _answer(
        self,
        ws,
        service,
        question,
        language,
        turn,
        cancelled,
        session_id,
        scope,
        autoplay,
    ):
        audio_sent = False
        await ws.send_json({"type": "state", "state": "understanding", "turn_id": turn})
        from .server import Ask

        try:
            result = await asyncio.to_thread(
                service.ask,
                Ask(
                    question=question,
                    language=language,
                    session=session_id,
                    scope=scope,
                ),
            )
            if turn in cancelled:
                return
            if result.get("type") == "clarification":
                await ws.send_json({**result, "turn_id": turn})
                await ws.send_json(
                    {"type": "state", "state": "asking", "turn_id": turn}
                )
                result = {
                    "answer": result["question"],
                    "spokenLanguage": language or "en",
                }
            else:
                await ws.send_json(
                    {
                        "type": "report",
                        "report": result,
                        "turn_id": turn,
                        "question": question,
                    }
                )
            if not autoplay:
                await ws.send_json({"type": "state", "state": "idle", "turn_id": turn})
                return False
            if (
                hasattr(service.tts, "available")
                and result.get("spokenLanguage", "en") not in service.tts.available()
            ):
                available = (
                    service.tts.available()
                    if hasattr(service.tts, "available")
                    else {}
                )
                if "en" in available:
                    result["spokenLanguage"] = "en"
                    await ws.send_json(
                        {
                            "type": "tts_fallback",
                            "requested": language or "en",
                            "spoken": "en",
                            "turn_id": turn,
                        }
                    )
                else:
                    await ws.send_json(
                        {
                            "type": "tts_unavailable",
                            "message": "No matching Piper voice is installed. The answer is available on screen.",
                            "turn_id": turn,
                        }
                    )
                    await ws.send_json({"type": "state", "state": "idle", "turn_id": turn})
                    return False
            await ws.send_json({"type": "state", "state": "speaking", "turn_id": turn})
            text = " ".join(
                filter(
                    None,
                    (result.get("source"), result.get("range"), result.get("answer")),
                )
            )[:1600]
            if text:
                sentences = service.tts.split_sentences(text)
                if turn not in cancelled:
                    await ws.send_json(
                        {
                            "type": "audio_start",
                            "turn_id": turn,
                            "mime": "audio/wav",
                            "chunks": len(sentences),
                        }
                    )
                    for index, sentence in enumerate(sentences):
                        if turn in cancelled:
                            break
                        synthesis_started = time.perf_counter()
                        audio = await asyncio.to_thread(
                            service.tts.speak,
                            sentence,
                            result.get("spokenLanguage", "en"),
                        )
                        if hasattr(service, "record_timing"):
                            service.record_timing(
                                "speech_synthesis",
                                (time.perf_counter() - synthesis_started) * 1000,
                            )
                        if turn in cancelled:
                            break
                        await ws.send_json(
                            {"type": "audio_chunk", "turn_id": turn, "index": index}
                        )
                        await ws.send_bytes(audio)
                    if turn not in cancelled:
                        await ws.send_json({"type": "audio_end", "turn_id": turn})
                        audio_sent = True
            if turn not in cancelled:
                await ws.send_json({"type": "state", "state": "idle", "turn_id": turn})
            return audio_sent
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            if turn not in cancelled:
                await ws.send_json(
                    {
                        "type": "error",
                        "message": str(exc)[:300]
                        if isinstance(exc, Problem)
                        else "Voice turn failed. Check the model and try again.",
                        "turn_id": turn,
                    }
                )
