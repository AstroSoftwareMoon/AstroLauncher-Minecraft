const nf = new Intl.NumberFormat("es", { notation: "compact", maximumFractionDigits: 1 });
export const count = (n: number) => nf.format(n);

export function size(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  const units = ["KB", "MB", "GB", "TB"];
  let n = bytes / 1024;
  let i = 0;
  while (n >= 1024 && i < units.length - 1) {
    n /= 1024;
    i++;
  }
  return `${n.toLocaleString("es", { maximumFractionDigits: n < 10 ? 1 : 0 })} ${units[i]}`;
}

export function duration(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const h = Math.floor(m / 60);
  if (h) return `${h} h ${m % 60} min`;
  return m ? `${m} min` : "menos de 1 min";
}

export function clock(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000));
  const p = (n: number) => String(n).padStart(2, "0");
  const h = Math.floor(s / 3600);
  return `${h ? `${h}:` : ""}${p(Math.floor(s / 60) % 60)}:${p(s % 60)}`;
}

export function date(value: string | number): string {
  const d = new Date(value);
  if (!value || Number.isNaN(d.getTime())) return "";
  return d.toLocaleDateString("es", { day: "numeric", month: "short", year: "numeric" });
}

export function ago(value: string | number): string {
  const t = new Date(value).getTime();
  if (!value || Number.isNaN(t)) return "nunca";
  const days = Math.floor((Date.now() - t) / 86_400_000);
  if (days <= 0) return "hoy";
  if (days === 1) return "ayer";
  if (days < 30) return `hace ${days} días`;
  return date(value);
}
