import { useState, type ReactNode } from "react";
import { getCurrentWindow } from "@tauri-apps/api/window";
import {
  Boxes, CircleAlert, CircleCheck, Ellipsis, Globe, Info, Layers, MessageCircle, Minus, Newspaper,
  Puzzle, Rocket, ScrollText, Server, Settings, Shirt, Square, UserRound, X, type LucideIcon,
} from "lucide-react";
import { call, native } from "../lib/api";
import { useStore, type Page } from "../lib/store";
import { Face } from "./SkinView";
import { IconButton } from "./ui";

const NAV: { page: Page; label: string; icon: LucideIcon }[][] = [
  [
    { page: "play", label: "Jugar", icon: Rocket },
    { page: "profiles", label: "Perfiles", icon: Boxes },
    { page: "catalog", label: "Catálogo", icon: Puzzle },
    { page: "worlds", label: "Mundos", icon: Globe },
    { page: "servers", label: "Servidores", icon: Server },
  ],
  [
    { page: "skins", label: "Skins", icon: Shirt },
    { page: "versions", label: "Versiones", icon: Layers },
    { page: "news", label: "Noticias", icon: Newspaper },
    { page: "logs", label: "Registros", icon: ScrollText },
    { page: "settings", label: "Ajustes", icon: Settings },
  ],
];
const DISCORD = "https://discord.gg/wPdVN2rhKy";

export function TitleBar() {
  const os = useStore((s) => s.os);
  if (!native) return null;
  const win = getCurrentWindow();
  return (
    <div className="titlebar" data-tauri-drag-region>
      {os !== "macos" && (
        <div className="window-buttons">
          <button type="button" aria-label="Minimizar" onClick={() => void win.minimize()}><Minus size={15} /></button>
          <button type="button" aria-label="Maximizar" onClick={() => void win.toggleMaximize()}><Square size={12} /></button>
          <button type="button" aria-label="Cerrar" className="close" onClick={() => void win.close()}><X size={16} /></button>
        </div>
      )}
    </div>
  );
}

export function Sidebar() {
  const { page, go, config, skin, news } = useStore();
  const [more, setMore] = useState(false);
  const name = config.ms_account?.name ?? config.username;
  const pick = (p: Page) => { setMore(false); go(p); };
  const item = ({ page: p, label, icon: Icon }: (typeof NAV)[0][0]) => (
    <button key={p} type="button" className="nav-item" aria-current={p === page ? "page" : undefined} onClick={() => pick(p)}>
      <Icon size={18} strokeWidth={2} aria-hidden />
      <span>{label}</span>
      {p === "news" && news?.update && <i className="dot" title="Hay una versión nueva" />}
    </button>
  );
  return (
    <nav className={`sidebar ${more ? "open" : ""}`} aria-label="Secciones">
      <button type="button" className="brand" onClick={() => pick("play")} aria-label="AstroLauncher, ir a Jugar">
        <img src="/logo.svg" alt="" /><b>Astro<em>Launcher</em></b>
      </button>
      <div className="nav-main">
        {NAV[0].map(item)}
        <button type="button" className="nav-item nav-more" aria-expanded={more} onClick={() => setMore(!more)}>
          <Ellipsis size={18} aria-hidden /><span>Más</span>
        </button>
      </div>
      <div className="nav-rest">
        {NAV[1].map(item)}
        <button type="button" className="nav-item" onClick={() => void call("open_url", { url: DISCORD })}>
          <MessageCircle size={18} aria-hidden /><span>Discord</span>
        </button>
        <button type="button" className="account" aria-current={page === "account" ? "page" : undefined} onClick={() => pick("account")}>
          <Face skin={skin} size={34} />
          <span><b>{name}</b><small>{config.ms_account ? "Cuenta Microsoft" : "Sin conexión"}</small></span>
          <UserRound size={15} aria-hidden />
        </button>
      </div>
    </nav>
  );
}

const TOAST_ICON = { ok: CircleCheck, error: CircleAlert, info: Info };

export function Toasts() {
  const { toasts, dismiss } = useStore();
  return (
    <div className="toasts" role="status" aria-live="polite">
      {toasts.map((t) => {
        const Icon = TOAST_ICON[t.kind];
        return (
          <div key={t.id} className={`toast toast-${t.kind}`}>
            <Icon size={18} aria-hidden /><p>{t.text}</p>
            <IconButton icon={X} label="Cerrar aviso" onClick={() => dismiss(t.id)} />
          </div>
        );
      })}
    </div>
  );
}

export function Page({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <main className={`page ${className}`}>{children}</main>;
}
