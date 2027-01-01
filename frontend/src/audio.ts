import { openInput } from "./microphones";
export async function capture(
  done: (b: Blob) => void,
  level: { current: number },
  deviceId = "",
) {
  const ctx = new AudioContext({ sampleRate: 16000 });
  let stream: MediaStream;
  try {
    await ctx.resume();
    stream = await openInput(deviceId);
  } catch (e) {
    await ctx.close();
    throw e;
  }
  const source = ctx.createMediaStreamSource(stream);
  const processor = ctx.createScriptProcessor(2048, 1, 1);
  let samples = new Int16Array(960000),
    n = 0,
    stopped = false;
  function stop(cancel = false) {
    if (stopped) return;
    stopped = true;
    clearTimeout(timer);
    processor.disconnect();
    source.disconnect();
    stream.getTracks().forEach((t) => t.stop());
    void ctx.close();
    level.current = 0;
    if (cancel) return;
    const h = new DataView(new ArrayBuffer(44));
    const str = (o: number, s: string) =>
      Array.from(s).forEach((c, i) => h.setUint8(o + i, c.charCodeAt(0)));
    str(0, "RIFF");
    h.setUint32(4, 36 + n * 2, true);
    str(8, "WAVEfmt ");
    h.setUint32(16, 16, true);
    h.setUint16(20, 1, true);
    h.setUint16(22, 1, true);
    h.setUint32(24, 16000, true);
    h.setUint32(28, 32000, true);
    h.setUint16(32, 2, true);
    h.setUint16(34, 16, true);
    str(36, "data");
    h.setUint32(40, n * 2, true);
    done(new Blob([h.buffer, samples.slice(0, n)], { type: "audio/wav" }));
  }
  const timer = window.setTimeout(() => stop(), 60000);
  processor.onaudioprocess = (e) => {
    let energy = 0;
    const a = e.inputBuffer.getChannelData(0);
    for (const v of a) {
      energy += v * v;
      if (n < samples.length)
        samples[n++] = Math.round(Math.max(-1, Math.min(1, v)) * 32767);
    }
    level.current = Math.min(1, Math.sqrt(energy / a.length) * 9);
    if (n === samples.length) stop();
  };
  source.connect(processor);
  processor.connect(ctx.destination);
  return stop;
}
