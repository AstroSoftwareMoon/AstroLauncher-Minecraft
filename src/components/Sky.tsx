import { fileUrl } from "../lib/api";
import { useStore } from "../lib/store";

// Medidas de fondo.jpg: el anillo se dibuja en las mismas coordenadas que la luna de la imagen.
const W = 1376, H = 768;
const MOON = { x: 1063, y: 212, r: 191 };
const RX = 262, RY = 66, TILT = -17;
const POINTS = 180;

/** Punto del anillo; t = 0 y t = 1 quedan detrás de la luna. */
function orbit(t: number): [number, number] {
  const a = -Math.PI / 2 - t * Math.PI * 2;
  const k = (TILT * Math.PI) / 180;
  const x = RX * Math.cos(a), y = RY * Math.sin(a);
  return [MOON.x + x * Math.cos(k) - y * Math.sin(k), MOON.y + x * Math.sin(k) + y * Math.cos(k)];
}
function arc(from: number, to: number): string {
  const n = Math.max(2, Math.ceil((to - from) * POINTS));
  let d = "";
  for (let i = 0; i <= n; i++) {
    const [x, y] = orbit(from + ((to - from) * i) / n);
    d += `${i ? "L" : "M"}${x.toFixed(1)} ${y.toFixed(1)}`;
  }
  return d;
}

function Ring({ from, to, className }: { from: number; to: number; className: string }) {
  if (to <= from) return null;
  // El cuarto inicial y el final pasan por detrás de la luna.
  const parts: [number, number, boolean][] = [[0, 0.25, true], [0.25, 0.75, false], [0.75, 1, true]];
  return (
    <>
      {parts.map(([a, b, behind]) => {
        const s = Math.max(a, from), e = Math.min(b, to);
        return e > s ? <path key={a} d={arc(s, e)} className={className} mask={behind ? "url(#behind)" : undefined} /> : null;
      })}
    </>
  );
}

export function Sky() {
  const { config, status, page } = useStore();
  const custom = config.background_image;
  const home = page === "play";
  const fraction = status.state === "running" ? 1 : status.state === "working" ? Math.max(0.015, status.progress?.fraction ?? 0) : 0;
  const [cx, cy] = orbit(fraction);
  const hidden = fraction < 0.25 || fraction > 0.75;
  const src = custom ? fileUrl(custom) : "/fondo.jpg";
  return (
    <div className={`sky ${home ? "" : "sky-away"}`} aria-hidden>
      <img
        src={src} alt="" className="sky-image" draggable={false}
        style={{ filter: `brightness(${config.bg_dim})${config.bg_blur ? ` blur(${config.bg_blur}px)` : ""}` }}
      />
      {!custom && (
        <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="xMidYMid slice" className={`orbit ${status.state}`}>
          <defs>
            <mask id="behind">
              <rect width={W} height={H} fill="#fff" />
              <circle cx={MOON.x} cy={MOON.y} r={MOON.r - 2} fill="#000" />
            </mask>
            <linearGradient id="ring" gradientUnits="userSpaceOnUse" x1={MOON.x - RX} y1={300} x2={MOON.x + RX} y2={130}>
              <stop offset="0" stopColor="#5fd0ff" />
              <stop offset=".55" stopColor="#8f8bff" />
              <stop offset="1" stopColor="#ff9fdc" />
            </linearGradient>
            <radialGradient id="engine">
              <stop offset="0" stopColor="#ffe9b0" stopOpacity=".95" />
              <stop offset=".4" stopColor="#ff9a3c" stopOpacity=".5" />
              <stop offset="1" stopColor="#ff6a1f" stopOpacity="0" />
            </radialGradient>
          </defs>
          <ellipse cx="560" cy="470" rx="210" ry="150" fill="url(#engine)" className="engine" />
          <Ring from={0} to={1} className="ring-track" />
          <Ring from={0} to={fraction} className="ring-glow" />
          <Ring from={0} to={fraction} className="ring-fill" />
          {status.state === "working" && (
            <g mask={hidden ? "url(#behind)" : undefined}>
              <rect x={cx - 7} y={cy - 7} width="14" height="14" className="ring-head" transform={`rotate(${TILT} ${cx} ${cy})`} />
            </g>
          )}
        </svg>
      )}
      <div className="sky-far" style={{ backgroundImage: `url("${src}")` }} />
      <div className="sky-shade" />
    </div>
  );
}
