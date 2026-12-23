export type Loader = "Vanilla" | "Fabric" | "Quilt" | "Forge" | "NeoForge" | "OptiFine";
export const LOADERS: Loader[] = ["Vanilla", "Fabric", "Quilt", "Forge", "NeoForge", "OptiFine"];

export interface Profile {
  version: string;
  loader: Loader;
  loader_version: string;
  ram_gb: number;
  jvm_preset: string;
  jvm_args: string;
  width: number;
  height: number;
  fullscreen: boolean;
  game_args: string;
  playtime_seconds: number;
  last_played: string;
}

export interface Server {
  name: string;
  address: string;
  category: string;
  favorite: boolean;
}

export interface Config {
  theme: "dark" | "light";
  username: string;
  active_profile: string;
  profiles: Record<string, Profile>;
  servers: Server[];
  minecraft_dir: string;
  java_path: string;
  show_snapshots: boolean;
  close_action: "keep" | "minimize" | "close";
  background_image: string;
  bg_blur: number;
  bg_dim: number;
  skin_variant: "classic" | "slim";
  ms_client_id: string;
  ms_account: { id: string; name: string } | null;
  ms_ready: boolean;
  total_playtime_s: number;
  total_launches: number;
}

export type Stage = "version" | "java" | "libraries" | "assets" | "loader" | "launch";
export interface Progress {
  stage: Stage;
  label: string;
  fraction: number;
  done: number;
  total: number;
}
export type Status =
  | { state: "idle" }
  | { state: "working"; profile: string; progress: Progress | null }
  | { state: "running"; profile: string; version: string; since: number };

export interface LogLine {
  level: "info" | "warn" | "error";
  text: string;
}
export interface Outcome {
  kind: "installed" | "finished" | "crashed" | "cancelled" | "closed";
  seconds: number;
  advice: string[];
}
export interface ManifestVersion {
  id: string;
  type: "release" | "snapshot" | "old_beta" | "old_alpha";
  releaseTime: string;
}
export interface Manifest {
  latest: { release: string; snapshot: string };
  versions: ManifestVersion[];
}
export interface InstalledVersion {
  id: string;
  base: string;
  type: string;
  size: number;
  usedBy: string[];
}
export type Kind = "mod" | "resourcepack" | "shader" | "datapack" | "modpack";
export interface Hit {
  project_id: string;
  slug: string;
  title: string;
  description: string;
  icon_url: string | null;
  downloads: number;
  author: string;
}
export interface LocalItem {
  file: string;
  name: string;
  enabled: boolean;
  size: number;
}
export interface Identity {
  project: string;
  title: string;
  icon: string | null;
  version: string;
}
export interface World {
  folder: string;
  name: string;
  icon: string | null;
  lastPlayed: number;
  mode: string;
  version: string | null;
  size: number;
}
export interface Backup {
  file: string;
  world: string;
  created: number;
  size: number;
}
export interface ServerStatus {
  motd: string;
  online: number;
  max: number;
  version: string;
  icon: string | null;
  ms: number;
}
export interface Cape {
  id: string;
  name: string;
  url: string;
  active: boolean;
}
export interface News {
  update: string | null;
  items: { title: string; tag: string; body: string; date: string; url: string }[];
}
export interface Bootstrap {
  config: Config;
  status: Status;
  ram: number;
  version: string;
  os: string;
}
