import { convertFileSrc, invoke as tauriInvoke, isTauri } from "@tauri-apps/api/core";
import { listen as tauriListen } from "@tauri-apps/api/event";
import { open, save } from "@tauri-apps/plugin-dialog";

export const native = isTauri();

/** En el navegador (`npm run dev`) se usan datos de ejemplo; nunca en la app compilada. */
const mock = import.meta.env.DEV && !native ? import("./mock") : null;

export async function call<T>(cmd: string, args?: Record<string, unknown>): Promise<T> {
  if (mock) return (await mock).handle(cmd, args ?? {}) as Promise<T>;
  return tauriInvoke<T>(cmd, args);
}

export async function listen<T>(event: string, fn: (payload: T) => void): Promise<() => void> {
  if (mock) return (await mock).listen(event, fn as (p: unknown) => void);
  return tauriListen<T>(event, (e) => fn(e.payload));
}

export function fileUrl(path: string): string {
  return native ? convertFileSrc(path) : path;
}

export async function pickFile(title: string, name: string, extensions: string[]): Promise<string | null> {
  if (!native) return null;
  return open({ title, multiple: false, directory: false, filters: [{ name, extensions }] });
}
export async function pickAnyFile(title: string): Promise<string | null> {
  if (!native) return null;
  return open({ title, multiple: false, directory: false });
}
export async function pickFolder(title: string): Promise<string | null> {
  if (!native) return null;
  return open({ title, multiple: false, directory: true });
}
export async function pickSave(title: string, defaultPath: string, name: string, ext: string): Promise<string | null> {
  if (!native) return null;
  return save({ title, defaultPath, filters: [{ name, extensions: [ext] }] });
}
