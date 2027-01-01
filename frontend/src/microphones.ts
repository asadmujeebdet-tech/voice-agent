export async function openInput(deviceId = "") {
  if (!navigator.mediaDevices?.getUserMedia)
    throw Error(
      "Open Voice Agent from Start.cmd in Chrome or Edge to use a microphone.",
    );
  const audio: MediaTrackConstraints = {
    channelCount: 1,
    echoCancellation: true,
    noiseSuppression: true,
    autoGainControl: true,
  };
  try {
    return await navigator.mediaDevices.getUserMedia({
      audio: deviceId ? { ...audio, deviceId: { exact: deviceId } } : audio,
    });
  } catch (error) {
    const name = (error as DOMException).name;
    if (deviceId && ["OverconstrainedError", "NotFoundError"].includes(name))
      throw Error(
        "The chosen input is disconnected. Select another microphone in Settings.",
      );
    if (name === "NotAllowedError")
      throw Error(
        "Allow microphone access in the browser and Windows Privacy settings.",
      );
    if (name === "NotReadableError")
      throw Error(
        "The microphone is busy. Close other audio apps or change the input in Settings.",
      );
    if (name === "NotFoundError")
      throw Error(
        "No microphone was found. Check Windows Sound → Input and reconnect the headset.",
      );
    throw error;
  }
}
