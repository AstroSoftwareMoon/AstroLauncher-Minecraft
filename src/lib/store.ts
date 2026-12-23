import { create } from "zustand";
import { call, listen } from "./api";
import type { Bootstrap, Config, LogLine, Manifest, News, Outcome, Profile, Status } from "./types";

export type Page =
  | "play" | "profiles" | "catalog" | "worlds" | "servers"
  | "versions" | "skins" | "news" | "logs" | "account" | "settings";

export interface Toast {
  id: number;
  kind: "ok" | "error" | "info";
  text: string;
}

interface State {
  ready: boolean;
  config: Config;
  status: Status;
  ram: number;
  version: string;
  os: string;
  page: Page;
  logs: LogLine[];
  toasts: Toast[];
  manifest: Manifest | null;
  manifestError: string | null;
  skin: string | null;
  news: News | null;
  crash: string[] | null;

  init(): Promise<void>;
  go(page: Page): void;
  toast(text: string, kind?: Toast["kind"]): void;
  dismiss(id: number): void;
  setConfig(config: Config): void;
  loadManifest(): Promise<void>;
  loadSkin(): Promise<void>;
  play(opts?: { mode?: "play" | "install" | "repair"; server?: string; world?: string }): Promise<void>;
}

const MAX_LOG = 4000;
let nextToast = 1;
let started = false;

export const useStore = create<State>((set, get) => ({
  ready: false,
  config: undefined as unknown as Config,
  status: { state: "idle" },
  ram: 8,
  version: "",
  os: "",
  page: "play",
  logs: [],
  toasts: [],
  manifest: null,
  manifestError: null,
  skin: null,
  news: null,
  crash: null,

  async init() {
    if (started) return;
    started = true;
    await listen<Status>("status", (status) => set({ status }));
    await listen<LogLine[]>("log", (lines) =>
      set((s) => ({ logs: [...s.logs, ...lines].slice(-MAX_LOG) })),
    );
    const boot = await call<Bootstrap>("bootstrap");
    set({ ...boot, ready: true });
    void get().loadManifest();
    void get().loadSkin();
    call<News>("news").then((news) => set({ news })).catch(() => {});
  },

  go: (page) => set({ page }),

  toast(text, kind = "info") {
    const id = nextToast++;
    set((s) => ({ toasts: [...s.toasts.slice(-2), { id, kind, text }] }));
    setTimeout(() => get().dismiss(id), kind === "error" ? 9000 : 4500);
  },
  dismiss: (id) => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })),
  setConfig: (config) => set({ config }),

  async loadManifest() {
    try {
      set({ manifest: await call<Manifest>("list_versions"), manifestError: null });
    } catch (e) {
      set({ manifestError: String(e) });
    }
  },
  async loadSkin() {
    set({ skin: await call<string | null>("current_skin").catch(() => null) });
  },

  async play({ mode = "play", server, world } = {}) {
    if (get().status.state !== "idle") {
      get().toast("Ya hay una partida o una instalación en marcha");
      return;
    }
    set({ logs: [], crash: null, page: "play" });
    try {
      const out = await call<Outcome>("play", { mode, server: server ?? null, world: world ?? null });
      if (out.kind === "crashed") set({ crash: out.advice });
      if (out.kind === "installed") {
        get().toast(mode === "repair" ? "Versión comprobada y reparada" : "Versión lista para jugar", "ok");
      }
    } catch (e) {
      get().toast(String(e), "error");
    } finally {
      const boot = await call<Bootstrap>("bootstrap").catch(() => null);
      if (boot) set({ config: boot.config, status: boot.status });
    }
  },
}));

export function useProfile(): [string, Profile] {
  const config = useStore((s) => s.config);
  return [config.active_profile, config.profiles[config.active_profile]];
}

/** Ejecuta un comando que devuelve la configuración nueva y muestra los errores. */
export async function mutate(cmd: string, args: Record<string, unknown>, done?: string): Promise<boolean> {
  const { setConfig, toast } = useStore.getState();
  try {
    setConfig(await call<Config>(cmd, args));
    if (done) toast(done, "ok");
    return true;
  } catch (e) {
    toast(String(e), "error");
    return false;
  }
}

/** Ejecuta un comando mostrando el error si falla. */
export async function attempt<T>(run: () => Promise<T>): Promise<T | undefined> {
  try {
    return await run();
  } catch (e) {
    useStore.getState().toast(String(e), "error");
    return undefined;
  }
}
