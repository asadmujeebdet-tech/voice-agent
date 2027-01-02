import { openInput } from "./microphones";
export type VoiceEvent =
  | { type: "state"; state: string; turn_id: number }
  | { type: "final_transcript"; text: string; turn_id: number }
  | { type: "partial_transcript"; text: string; turn_id: number }
  | { type: "report"; question: string; report: any; turn_id: number }
  | {
      type: "clarification";
      question: string;
      slot?: string;
      resume_question?: string;
      choices: { label: string; value: string }[];
      turn_id: number;
    }
  | { type: "audio_start"; mime: string; turn_id: number; chunks?: number }
  | { type: "audio_chunk"; index: number; turn_id: number }
  | { type: "audio_end"; turn_id: number }
  | { type: "error"; message: string; turn_id: number }
  | { type: "audio_warning"; message: string; turn_id: number }
  | { type: "thinking_cue"; text: string; turn_id: number }
  | { type: "tts_fallback"; requested: string; spoken: string; turn_id: number }
  | { type: "tts_unavailable"; message: string; turn_id: number };

export async function startStreaming(
  onEvent: (event: VoiceEvent) => void,
  onAudio: (blob: Blob, turnId: number) => void,
  options: {
    scope: string;
    language: string;
    session: string;
    autoplay: boolean;
  },
  deviceId: string,
  level: { current: number },
  onClosed: () => void,
) {
  const socket = new WebSocket(
    (location.protocol === "https:" ? "wss://" : "ws://") +
      location.host +
      "/api/voice",
  );
  const context = new AudioContext({ sampleRate: 16000 });
  let stream: MediaStream | undefined,
    node: AudioWorkletNode | undefined,
    source: MediaStreamAudioSourceNode | undefined,
    gain: GainNode | undefined,
    closed = false;
  let readyResolve: () => void, readyReject: (e: Error) => void;
  const ready = new Promise<void>((resolve, reject) => {
    readyResolve = resolve;
    readyReject = reject;
  });
  socket.onopen = () => readyResolve();
  socket.onerror = () => readyReject(new Error("Voice connection failed."));
  function release() {
    node?.disconnect();
    source?.disconnect();
    gain?.disconnect();
    stream?.getTracks().forEach((t) => t.stop());
    level.current = 0;
    if (context.state !== "closed") void context.close();
  }
  socket.onclose = () => {
    if (!closed) {
      closed = true;
      release();
      readyReject(new Error("Voice connection closed."));
      onClosed();
    }
  };
  let audioNext = false,
    pendingAudioTurn = 0,
    latestTurn = 0;
  socket.onmessage = (e) => {
    if (closed) return;
    if (typeof e.data !== "string") {
      if (audioNext && pendingAudioTurn >= latestTurn)
        onAudio(new Blob([e.data], { type: "audio/wav" }), pendingAudioTurn);
      audioNext = false;
      return;
    }
    try {
      const data = JSON.parse(e.data) as VoiceEvent;
      if (typeof data.turn_id === "number") {
        if (data.turn_id < latestTurn) return;
        if (data.turn_id > latestTurn) {
          latestTurn = data.turn_id;
          audioNext = false;
        }
      }
      if (data.type === "audio_start") {
        audioNext = true;
        pendingAudioTurn = data.turn_id;
      } else if (data.type === "audio_chunk") {
        audioNext = true;
        pendingAudioTurn = data.turn_id;
      } else if (data.type === "audio_end") audioNext = false;
      onEvent(data);
    } catch {}
  };
  try {
    await ready;
    await context.audioWorklet.addModule("/audio-worklet.js");
    await context.resume();
    stream = await openInput(deviceId);
    if (closed) throw Error("Voice connection closed. Try again.");
    source = context.createMediaStreamSource(stream);
    node = new AudioWorkletNode(context, "voice-frame-processor");
    gain = context.createGain();
    gain.gain.value = 0;
    node.port.onmessage = (e) => {
      if (socket.readyState === WebSocket.OPEN) {
        const data = new Int16Array(e.data);
        let power = 0;
        for (const n of data) power += n * n;
        level.current = Math.min(1, Math.sqrt(power / data.length) / 2800);
        socket.send(e.data);
      }
    };
    source.connect(node);
    node.connect(gain);
    gain.connect(context.destination);
    socket.send(JSON.stringify({ type: "start", ...options }));
  } catch (e) {
    closed = true;
    socket.close();
    release();
    throw e;
  }
  return {
    interrupt() {
      if (socket.readyState === WebSocket.OPEN)
        socket.send(JSON.stringify({ type: "interrupt" }));
    },
    playbackDone() {
      if (socket.readyState === WebSocket.OPEN)
        socket.send(JSON.stringify({ type: "playback_done" }));
    },
    stop() {
      if (closed) return;
      closed = true;
      if (socket.readyState === WebSocket.OPEN)
        socket.send(JSON.stringify({ type: "stop" }));
      socket.close();
      release();
    },
  };
}
