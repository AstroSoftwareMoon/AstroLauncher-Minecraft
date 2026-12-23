import { useEffect, useRef, useState } from "react";
import { IdleAnimation, SkinViewer, WalkingAnimation } from "skinview3d";
import steve from "../assets/steve";

/** Jugador en 3D. Si no hay WebGL se dibuja la skin de frente en 2D. */
export function SkinView({ skin, slim, cape, width, height, interactive, walking }: {
  skin: string | null; slim: boolean; cape?: string | null;
  width: number; height: number; interactive?: boolean; walking?: boolean;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const viewer = useRef<SkinViewer | null>(null);
  const [flat, setFlat] = useState(false);
  const src = skin ?? steve();

  useEffect(() => {
    if (flat || !canvas.current) return;
    let v: SkinViewer;
    try {
      v = new SkinViewer({ canvas: canvas.current, width, height, zoom: interactive ? 0.82 : 0.92 });
    } catch {
      setFlat(true);
      return;
    }
    v.controls.enabled = !!interactive;
    v.controls.enableZoom = false;
    v.controls.enablePan = false;
    v.playerObject.rotation.y = interactive ? 0.45 : -0.5;
    v.cameraLight.intensity = 1.1;
    v.globalLight.intensity = 2.4;
    viewer.current = v;
    // No gasta GPU mientras la ventana está oculta (por ejemplo, durante la partida).
    const visibility = () => { v.renderPaused = document.hidden; };
    document.addEventListener("visibilitychange", visibility);
    return () => {
      document.removeEventListener("visibilitychange", visibility);
      v.dispose();
      viewer.current = null;
    };
  }, [flat, interactive, width, height]);

  useEffect(() => {
    const v = viewer.current;
    if (!v) return;
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    v.animation = still ? null : walking ? new WalkingAnimation() : new IdleAnimation();
    if (v.animation) v.animation.speed = walking ? 0.6 : 0.8;
  }, [walking, flat, interactive, width, height]);

  useEffect(() => {
    void Promise.resolve(viewer.current?.loadSkin(src, { model: slim ? "slim" : "default" })).catch(() => {});
  }, [src, slim, flat, interactive, width, height]);

  useEffect(() => {
    const v = viewer.current;
    if (!v) return;
    if (cape) void Promise.resolve(v.loadCape(cape)).catch(() => v.loadCape(null));
    else v.loadCape(null);
  }, [cape, flat, interactive, width, height]);

  if (flat) return <FlatSkin src={src} slim={slim} height={height * 0.8} />;
  return <canvas ref={canvas} className="skin-canvas" role="img" aria-label="Tu personaje" style={{ width, height }} />;
}

function FlatSkin({ src, slim, height }: { src: string; slim: boolean; height: number }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const img = new Image();
    img.onload = () => {
      const g = ref.current?.getContext("2d");
      if (!g) return;
      const k = img.width / 64;
      const old = img.height * 2 === img.width;
      const arm = slim ? 3 : 4;
      const put = (x: number, y: number, w: number, h: number, dx: number, dy: number) =>
        g.drawImage(img, x * k, y * k, w * k, h * k, dx, dy, w, h);
      g.imageSmoothingEnabled = false;
      g.clearRect(0, 0, 16, 32);
      put(8, 8, 8, 8, 4, 0); put(20, 20, 8, 12, 4, 8);
      put(44, 20, arm, 12, 4 - arm, 8); put(4, 20, 4, 12, 4, 20);
      if (old) { put(44, 20, arm, 12, 12, 8); put(4, 20, 4, 12, 8, 20); }
      else {
        put(36, 52, arm, 12, 12, 8); put(20, 52, 4, 12, 8, 20);
        put(20, 36, 8, 12, 4, 8); put(44, 36, arm, 12, 4 - arm, 8); put(52, 52, arm, 12, 12, 8);
        put(4, 36, 4, 12, 4, 20); put(4, 52, 4, 12, 8, 20);
      }
      put(40, 8, 8, 8, 4, 0);
    };
    img.src = src;
  }, [src, slim]);
  return (
    <canvas ref={ref} width={16} height={32} className="pixel" role="img" aria-label="Tu personaje" style={{ height }} />
  );
}

/** Cara del jugador (con la capa del sombrero) para el botón de cuenta. */
export function Face({ skin, size }: { skin: string | null; size: number }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const src = skin ?? steve();
  useEffect(() => {
    const img = new Image();
    img.onload = () => {
      const g = ref.current?.getContext("2d");
      if (!g) return;
      const k = img.width / 64;
      g.imageSmoothingEnabled = false;
      g.clearRect(0, 0, 8, 8);
      g.drawImage(img, 8 * k, 8 * k, 8 * k, 8 * k, 0, 0, 8, 8);
      g.drawImage(img, 40 * k, 8 * k, 8 * k, 8 * k, 0, 0, 8, 8);
    };
    img.src = src;
  }, [src]);
  return <canvas ref={ref} width={8} height={8} className="pixel face" style={{ width: size, height: size }} aria-hidden />;
}
