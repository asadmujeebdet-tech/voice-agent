import { useEffect, useRef } from "react";
export function Wave({ level }: { level: { current: number } }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const el = ref.current!,
      c = el.getContext("2d")!;
    let frame = 0,
      then = -100,
      amp = 0;
    const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    function paint(time: number) {
      frame = requestAnimationFrame(paint);
      if (time - then < (reduced ? 400 : 42) || document.hidden) return;
      then = time;
      const w = el.clientWidth,
        h = el.clientHeight,
        d = Math.min(devicePixelRatio, 2);
      if (!w || !h) return;
      if (el.width !== Math.round(w * d) || el.height !== Math.round(h * d)) {
        el.width = w * d;
        el.height = h * d;
      }
      c.setTransform(d, 0, 0, d, 0, 0);
      c.clearRect(0, 0, w, h);
      const grad = c.createLinearGradient(0, 0, w, 0);
      [
        "#448bff00",
        "#399dff",
        "#40e6f9",
        "#65ffdb",
        "#5cddff",
        "#687dff",
        "#676bff00",
      ].forEach((v, i) => grad.addColorStop(i / 6, v));
      c.strokeStyle = grad;
      c.fillStyle = grad;
      c.globalCompositeOperation = "lighter";
      const t = reduced ? 0 : time / 1800;
      amp = amp * 0.7 + level.current * 0.3;
      for (let l = 0; l < 43; l++) {
        const u = l / 42;
        c.beginPath();
        c.globalAlpha = l % 7 === 0 ? 0.39 : 0.1;
        c.lineWidth = l % 7 === 0 ? 1 : 0.7;
        for (let x = 0; x <= w; x += 3) {
          const a = x / w,
            q = (a - 0.5) * 2,
            b = Math.abs(q);
          const envelope =
            Math.exp(-Math.pow((b - 0.36) * 3.2, 2)) * (1 - b * 0.75);
          const y =
            h * 0.5 +
            (Math.sin(a * 20 + t + u * 3) * 0.65 +
              Math.sin(a * 34 - t * 0.8 + u * 1.8) * 0.27 +
              Math.cos(q * 9 - t) * 0.35) *
              h *
              (0.28 + amp * 0.17) *
              envelope +
            (u - 0.5) * (1 - b) * 23;
          if (x === 0) c.moveTo(x, y);
          else c.lineTo(x, y);
        }
        c.stroke();
      }
      for (let i = 0; i < 520; i++) {
        const a = (i * 0.618034) % 1;
        const y =
          h * 0.5 +
          Math.sin(i * 27 + t * 0.6) *
            Math.pow(((i * 17) % 47) / 47, 2) *
            h *
            0.47 *
            Math.sin(a * Math.PI);
        c.globalAlpha = 0.28 + 0.2 * Math.sin(i * 48 + t);
        c.fillRect(a * w, y, 1.2, 1.2);
      }
    }
    frame = requestAnimationFrame(paint);
    return () => cancelAnimationFrame(frame);
  }, [level]);
  return <canvas ref={ref} className="wave" aria-hidden />;
}
