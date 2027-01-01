import { useEffect, useRef } from "react";

type Props = {
  state: "idle" | "listening" | "understanding" | "fetching" | "speaking" | "asking";
  level: { current: number };
};

export function NeuralCore({ state, level }: Props) {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current!;
    const ctx = canvas.getContext("2d")!;
    const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    let frame = 0;
    let last = 0;
    let amplitude = 0;
    const nodes = Array.from({ length: 42 }, (_, i) => {
      const angle = i * 2.399963229728653;
      const radius = 0.28 + ((i * 17) % 61) / 100;
      return {
        x: Math.cos(angle) * radius,
        y: Math.sin(angle) * radius,
        z: ((i * 29) % 97) / 48 - 1,
        seed: i * 1.731,
        cluster: i % 4,
      };
    });

    function paint(now: number) {
      frame = requestAnimationFrame(paint);
      if (document.hidden || now - last < (reduced ? 450 : 32)) return;
      last = now;
      const w = canvas.clientWidth;
      const h = canvas.clientHeight;
      const d = Math.min(devicePixelRatio, 2);
      if (!w || !h) return;
      if (canvas.width !== Math.round(w * d) || canvas.height !== Math.round(h * d)) {
        canvas.width = Math.round(w * d);
        canvas.height = Math.round(h * d);
      }
      ctx.setTransform(d, 0, 0, d, 0, 0);
      ctx.clearRect(0, 0, w, h);

      const phase = reduced ? 0 : now / 1500;
      amplitude = amplitude * 0.76 + Math.max(0, Math.min(1, level.current)) * 0.24;
      const rotation = reduced ? 0 : phase * (state === "listening" ? 0.12 : 0.2);
      const cy = Math.cos(rotation);
      const sy = Math.sin(rotation);
      const cx = Math.cos(rotation * 0.63);
      const sx = Math.sin(rotation * 0.63);
      const scale = Math.min(w, h) * 0.48;
      const expand = state === "listening" ? 1 + amplitude * 0.42 : 1;

      const points = nodes.map((node, i) => {
        const x = node.x * cy - node.z * sy;
        const z1 = node.x * sy + node.z * cy;
        const y = node.y * cx - z1 * sx;
        const z = node.y * sx + z1 * cx;
        const pulse = state === "understanding" || state === "speaking"
          ? (Math.sin(phase * 3.2 - i * 0.42) + 1) * 0.5
          : 0;
        const perspective = 1.5 / (2.7 + z);
        const spread = expand * (1 + pulse * 0.035);
        return {
          x: w * 0.5 + x * perspective * scale * spread,
          y: h * 0.5 + y * perspective * scale * spread,
          z,
          pulse,
          cluster: node.cluster,
          index: i,
        };
      });

      const maxDistance = Math.min(w, h) * 0.31;
      for (let i = 0; i < points.length; i++) {
        for (let j = i + 1; j < points.length; j++) {
          const a = points[i];
          const b = points[j];
          const distance = Math.hypot(a.x - b.x, a.y - b.y);
          if (distance > maxDistance) continue;
          const depth = Math.max(0.12, 1 - Math.abs(a.z - b.z) * 0.25);
          const travelling = state === "understanding" || state === "speaking"
            ? (Math.sin(phase * 4 - (i + j) * 0.19) + 1) * 0.5
            : 0;
          const fetching = state === "fetching" && a.cluster === b.cluster;
          ctx.strokeStyle = fetching ? "#75edb4" : "#58d9e8";
          ctx.globalAlpha = (0.07 + travelling * 0.28) * depth *
            (1 - distance / maxDistance);
          ctx.lineWidth = fetching || travelling > 0.85 ? 1.35 : 0.7;
          ctx.beginPath();
          ctx.moveTo(a.x, a.y);
          ctx.lineTo(b.x, b.y);
          ctx.stroke();
        }
      }

      for (const point of points) {
        const fetchCluster = state === "fetching" && point.cluster === Math.floor(phase * 1.7) % 4;
        const color = state === "asking"
          ? "#b4a6ff"
          : fetchCluster
            ? "#83f5b6"
            : state === "fetching"
              ? "#3d817c"
              : "#91f4e9";
        const radius = (1.4 + Math.max(0, point.z + 1) * 1.15) +
          (state === "listening" ? amplitude * 3.2 : 0) +
          point.pulse * (state === "speaking" ? 2.2 : 1.2);
        ctx.globalAlpha = 0.42 + Math.max(0, point.z + 1) * 0.27 + point.pulse * 0.25;
        ctx.fillStyle = color;
        ctx.beginPath();
        ctx.arc(point.x, point.y, radius, 0, Math.PI * 2);
        ctx.fill();
      }

      const halo = ctx.createRadialGradient(w / 2, h / 2, 2, w / 2, h / 2, scale * 0.72);
      halo.addColorStop(0, state === "asking" ? "#8c7dff12" : "#5de9df15");
      halo.addColorStop(1, "#5de9df00");
      ctx.globalAlpha = 1;
      ctx.fillStyle = halo;
      ctx.fillRect(0, 0, w, h);
      ctx.globalAlpha = 1;
    }

    frame = requestAnimationFrame(paint);
    return () => cancelAnimationFrame(frame);
  }, [state, level]);

  return <canvas ref={ref} className="wave neural-core" role="img" aria-label={"3D neural network " + state} />;
}
