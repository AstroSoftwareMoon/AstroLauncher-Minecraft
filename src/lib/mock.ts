// Datos de ejemplo para trabajar en la interfaz desde un navegador, sin el núcleo en Rust.
import type { Config, Hit, LocalItem, LogLine, Profile, Status } from "./types";

const base: Profile = {
  version: "1.21.4", loader: "Vanilla", loader_version: "", ram_gb: 4, jvm_preset: "g1", jvm_args: "",
  width: 1280, height: 720, fullscreen: false, game_args: "", playtime_seconds: 0, last_played: "",
};
const day = 86_400_000;
let config: Config = {
  theme: "dark", username: "Steve", active_profile: "Supervivencia",
  profiles: {
    Supervivencia: { ...base, loader: "Fabric", ram_gb: 6, playtime_seconds: 151_200, last_played: new Date(Date.now() - day).toISOString() },
    Principal: { ...base, playtime_seconds: 9_400, last_played: new Date(Date.now() - 9 * day).toISOString() },
    "PvP clásico": { ...base, version: "1.8.9", loader: "OptiFine", ram_gb: 2 },
  },
  servers: [
    { name: "Hypixel", address: "mc.hypixel.net", category: "Minijuegos", favorite: true },
    { name: "2b2t", address: "2b2t.org", category: "Anarquía", favorite: true },
    { name: "Wynncraft", address: "play.wynncraft.com", category: "MMORPG", favorite: true },
    { name: "CubeCraft", address: "play.cubecraft.net", category: "Minijuegos", favorite: false },
    { name: "Mineplex", address: "mineplex.com", category: "Clásicos", favorite: false },
  ],
  minecraft_dir: "/home/steve/.astrolauncher", java_path: "", show_snapshots: false, close_action: "keep",
  background_image: "", bg_blur: 0, bg_dim: 1, skin_variant: "classic", ms_client_id: "", ms_account: null,
  ms_ready: false, total_playtime_s: 160_600, total_launches: 87,
};
let status: Status = { state: "idle" };
let cancelled = false;
const listeners: Record<string, ((p: unknown) => void)[]> = {};
const emit = (e: string, p: unknown) => listeners[e]?.forEach((f) => f(p));
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));
const push = (s: Status) => { status = s; emit("status", s); };

export function listen(event: string, fn: (p: unknown) => void) {
  (listeners[event] ??= []).push(fn);
  return () => { listeners[event] = listeners[event].filter((f) => f !== fn); };
}

const versions = [
  ...["1.21.4", "1.21.3", "1.21.1", "1.21", "1.20.6", "1.20.4", "1.20.1", "1.19.4", "1.18.2", "1.16.5", "1.12.2", "1.8.9", "1.7.10"].map((id, i) => ({ id, type: "release", releaseTime: new Date(Date.UTC(2024, 11 - i * 5, 3)).toISOString() })),
  ...Array.from({ length: 300 }, (_, i) => ({ id: `24w${String(46 - (i % 45)).padStart(2, "0")}${"abcdefg"[Math.floor(i / 45)]}`, type: "snapshot", releaseTime: new Date(Date.UTC(2024, 10, 20 - i)).toISOString() })),
  { id: "b1.7.3", type: "old_beta", releaseTime: "2011-07-07T22:00:00Z" },
];
const hits: Hit[] = [
  ["Sodium", "Motor de renderizado que multiplica los FPS y reduce los tirones.", 98_200_000, "jellysquid3"],
  ["Fabric API", "Funciones comunes que necesitan la mayoría de mods de Fabric.", 121_000_000, "modmuss50"],
  ["Iris Shaders", "Carga shaders de OptiFine manteniendo el rendimiento de Sodium.", 71_500_000, "coderbot"],
  ["Lithium", "Optimiza la lógica del juego sin cambiar cómo se comporta.", 60_300_000, "jellysquid3"],
  ["Mod Menu", "Añade un menú para ver y configurar tus mods.", 74_100_000, "Prospector"],
  ["Entity Culling", "No dibuja lo que no puedes ver.", 58_900_000, "tr7zw"],
  ["Simple Voice Chat", "Chat de voz por proximidad dentro del juego.", 39_700_000, "henkelmax"],
].map(([title, description, downloads, author], i) => ({ project_id: `p${i}`, slug: `p${i}`, title, description, downloads, author, icon_url: null }) as Hit);
let mods: LocalItem[] = [
  { file: "sodium.jar", name: "sodium-fabric-0.6.5", enabled: true, size: 1_300_000 },
  { file: "fabric-api.jar", name: "fabric-api-0.114", enabled: true, size: 2_200_000 },
  { file: "modmenu.jar", name: "modmenu-13", enabled: false, size: 900_000 },
];

async function play(args: Record<string, unknown>) {
  cancelled = false;
  const steps = [["version", "Preparando la versión", 0.04], ["java", "Java para esta versión", 0.22], ["libraries", "Librerías del juego", 0.42], ["assets", "Sonidos, idiomas y texturas", 0.84], ["loader", "Preparando el loader", 0.97], ["launch", "Preparando la partida", 1]] as const;
  let f = 0;
  for (const [stage, label, end] of steps) {
    const start = f;
    while (f < end) {
      if (cancelled) { push({ state: "idle" }); return { kind: "cancelled", seconds: 0, advice: [] }; }
      f = Math.min(end, f + 0.006);
      push({ state: "working", profile: config.active_profile, progress: { stage, label, fraction: f, done: ((f - start) / (end - start)) * 4e8, total: 4e8 } });
      await wait(60);
    }
  }
  if (args.mode !== "play") { push({ state: "idle" }); return { kind: "installed", seconds: 0, advice: [] }; }
  push({ state: "running", profile: config.active_profile, version: "1.21.4", since: Date.now() });
  const samples: LogLine[] = [
    { level: "info", text: "[Render thread/INFO] Setting user: Steve" },
    { level: "warn", text: "[Render thread/WARN] Missing sound for event: minecraft:item.goat_horn.play" },
    { level: "info", text: "[Render thread/INFO] OpenAL initialized on device" },
    { level: "error", text: "[IO-Worker-3/ERROR] Couldn't load icon" },
  ];
  for (let i = 0; !cancelled; i++) { emit("log", [samples[i % 4]]); await wait(900); }
  push({ state: "idle" });
  return { kind: "finished", seconds: 60, advice: [] };
}

export async function handle(cmd: string, a: Record<string, any>): Promise<unknown> {
  await wait(60);
  const set = (patch: Partial<Config>) => (config = { ...config, ...patch });
  switch (cmd) {
    case "bootstrap": return { config, status, ram: 16, version: "5.0.0", os: "linux" };
    case "save_settings": return set(a.patch);
    case "set_username": return set({ username: a.name });
    case "select_profile": return set({ active_profile: a.name });
    case "create_profile": return set({ profiles: { ...config.profiles, [a.name]: { ...base, version: a.version, loader: a.loader } }, active_profile: a.name });
    case "duplicate_profile": return set({ profiles: { ...config.profiles, [a.newName]: { ...config.profiles[a.name] } }, active_profile: a.newName });
    case "save_profile": {
      const name = a.rename ?? a.name;
      return set({
        profiles: Object.fromEntries(Object.entries(config.profiles).map(([k, v]) => (k === a.name ? [name, a.profile] : [k, v]))),
        active_profile: config.active_profile === a.name ? name : config.active_profile,
      });
    }
    case "delete_profile": {
      const { [a.name]: _gone, ...profiles } = config.profiles;
      return set({ profiles, active_profile: Object.keys(profiles)[0] });
    }
    case "list_versions": return { latest: { release: "1.21.4", snapshot: "24w46a" }, versions };
    case "installed_versions": return [
      { id: "fabric-loader-0.16.9-1.21.4", base: "1.21.4", type: "release", size: 27_400_000, usedBy: ["Supervivencia"] },
      { id: "1.21.4", base: "1.21.4", type: "release", size: 28_100_000, usedBy: ["Principal"] },
      { id: "1.8.9", base: "1.8.9", type: "release", size: 8_900_000, usedBy: [] },
    ];
    case "loader_versions": return ["0.16.9", "0.16.8", "0.16.7"];
    case "play": return play(a);
    case "cancel": cancelled = true; return null;
    case "search_content": {
      const q = a.query.text.toLowerCase();
      const found = hits.filter((h) => h.title.toLowerCase().includes(q));
      return { hits: found, total_hits: found.length };
    }
    case "install_content": await wait(900); return { installed: ["x.jar"], warnings: [] };
    case "list_content": return a.kind === "mod" ? mods : [];
    case "identify_content": return { "sodium.jar": { project: "p0", title: "Sodium", icon: null, version: "0.6.5" }, "fabric-api.jar": { project: "p1", title: "Fabric API", icon: null, version: "0.114.0" }, "modmenu.jar": { project: "p4", title: "Mod Menu", icon: null, version: "13.0.0" } };
    case "toggle_content": mods = mods.map((m) => (m.file === a.file ? { ...m, enabled: !m.enabled } : m)); return null;
    case "remove_content": mods = mods.filter((m) => m.file !== a.file); return null;
    case "update_mods": return [];
    case "list_worlds": return {
      worlds: [
        { folder: "Valle", name: "Valle de los cerezos", icon: null, lastPlayed: Date.now() - day, mode: "Supervivencia", version: "1.21.4", size: 412_000_000 },
        { folder: "Base lunar", name: "Base lunar", icon: null, lastPlayed: Date.now() - 6 * day, mode: "Creativo", version: "1.21.4", size: 96_000_000 },
      ],
      backups: [{ file: "Valle__20241201.zip", world: "Valle de los cerezos", created: Date.now() - 3 * day, size: 188_000_000 }],
    };
    case "backup_world": await wait(700); return "copia.zip";
    case "ping_server": {
      await wait(300);
      if (a.address === "mineplex.com") throw "Sin respuesta";
      const n = [...a.address].reduce((x: number, c: string) => x + c.charCodeAt(0), 0);
      return { motd: "Bienvenido al servidor", online: n * 17, max: n * 40, version: "1.21", icon: null, ms: 20 + (n % 90) };
    }
    case "save_server": return set({ servers: a.previous ? config.servers.map((s) => (s.address === a.previous ? a.server : s)) : [a.server, ...config.servers] });
    case "delete_server": return set({ servers: config.servers.filter((s) => s.address !== a.address) });
    case "current_skin": return null;
    case "list_capes": return [];
    case "list_logs": return ["logs/latest.log"];
    case "read_log": return { lines: [{ level: "info", text: "[main/INFO] Loading Minecraft 1.21.4" }, { level: "error", text: "java.lang.OutOfMemoryError: Java heap space" }], advice: ["Falta memoria: ajusta la RAM asignada en el perfil."] };
    case "news": return { update: null, items: [{ title: "AstroLauncher 5.0", tag: "v5.0.0", body: "## Novedades\n\n- Interfaz **nueva**\n- Visor de skins en 3D", date: "2026-12-22T10:00:00Z", url: "https://github.com" }] };
    case "test_java": return 'openjdk version "21.0.5"';
    case "open_url": window.open(a.url, "_blank", "noopener"); return null;
    case "open_folder": return null;
    default: throw `«${cmd}» solo funciona en la aplicación de escritorio`;
  }
}
