let cached = "";

/** Skin propia de reserva para cuando no hay conexión: un astronauta del launcher. */
export default function skin(): string {
  if (cached) return cached;
  const c = document.createElement("canvas");
  c.width = c.height = 64;
  const g = c.getContext("2d")!;
  const box = (color: string, x: number, y: number, w: number, h: number) => {
    g.fillStyle = color;
    g.fillRect(x, y, w, h);
  };
  const suit = "#e9edf6", shade = "#c3ccdf", trim = "#ff8a3d", dark = "#33405f";
  box(suit, 0, 8, 32, 8); box(suit, 8, 0, 16, 8);
  box("#18223f", 9, 10, 6, 5); box("#5fb7f5", 10, 11, 4, 3); box("#d5f0ff", 10, 11, 1, 1);
  for (const [x, y] of [[0, 16], [16, 48], [40, 16], [32, 48]] as const) {
    box(suit, x, y + 4, 16, 12); box(shade, x + 4, y, 8, 4);
    box(trim, x, y + 8, 16, 1); box(dark, x, y + 13, 16, 3);
  }
  box(suit, 16, 20, 24, 12); box(shade, 20, 16, 16, 4);
  box(dark, 21, 22, 6, 4); box(trim, 22, 23, 1, 1); box("#6fe0a3", 24, 23, 1, 1); box("#6cc4ff", 25, 24, 1, 1);
  box(shade, 16, 28, 24, 1); box(shade, 32, 20, 8, 9); box(trim, 34, 22, 4, 1);
  cached = c.toDataURL();
  return cached;
}
