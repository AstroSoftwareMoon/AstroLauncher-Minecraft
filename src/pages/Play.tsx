import { useEffect, useState } from "react";
import { Globe, Play as PlayIcon, Square, Terminal, Wrench, X } from "lucide-react";
import { SkinView } from "../components/SkinView";
import { Page } from "../components/Shell";
import { Button, IconButton, Select, Thumb } from "../components/ui";
import { VersionPicker } from "../components/VersionPicker";
import { call } from "../lib/api";
import { ago, clock, duration, size } from "../lib/format";
import { mutate, useProfile, useStore } from "../lib/store";
import { LOADERS, type Loader, type ServerStatus, type Status, type World } from "../lib/types";

export function Play() {
  const { config, status, skin, logs, go } = useStore();
  const [name, profile] = useProfile();
  const idle = status.state === "idle";
  const save = (patch: Partial<typeof profile>) =>
    mutate("save_profile", { name, profile: { ...profile, ...patch }, rename: null });

  return (
    <Page className="play">
      <section className="hero">
        <h1>{name}</h1>
        <p className="hero-line">
          {profile.version || "Última versión"}
          {profile.loader !== "Vanilla" && ` con ${profile.loader}`}
        </p>
        <p className="hero-sub">
          {profile.playtime_seconds > 0
            ? `${duration(profile.playtime_seconds)} jugados, última vez ${ago(profile.last_played)}`
            : "Listo para el primer despegue"}
        </p>
      </section>
      <div className="stage">
        <SkinView skin={skin} slim={config.skin_variant === "slim"} width={230} height={350} walking={status.state === "running"} />
      </div>
      <div className="dock">
        {idle ? <QuickJoin /> : <Flight status={status} onLogs={() => go("logs")} last={logs.at(-1)?.text} />}
        <div className="launchbar">
          <label className="launch-field">
            <span>Perfil</span>
            <Select
              label="Perfil" value={name} disabled={!idle}
              options={Object.entries(config.profiles).map(([k, p]) => ({ value: k, label: k, note: `${p.version || "última"} ${p.loader === "Vanilla" ? "" : p.loader}` }))}
              onChange={(v) => void mutate("select_profile", { name: v })}
            />
          </label>
          <label className="launch-field">
            <span>Versión</span>
            <VersionPicker value={profile.version} disabled={!idle} onChange={(version) => void save({ version, loader_version: "" })} />
          </label>
          <label className="launch-field">
            <span>Loader</span>
            <Select<Loader>
              label="Loader" value={profile.loader} disabled={!idle}
              options={LOADERS.map((l) => ({ value: l, label: l }))}
              onChange={(loader) => void save({ loader, loader_version: "" })}
            />
          </label>
          <LaunchButton status={status} />
        </div>
      </div>
    </Page>
  );
}

function LaunchButton({ status }: { status: Status }) {
  const play = useStore((s) => s.play);
  if (status.state === "idle") {
    return (
      <div className="launch-group">
        <IconButton icon={Wrench} label="Comprobar y reparar esta versión" onClick={() => void play({ mode: "repair" })} />
        <button type="button" className="launch" onClick={() => void play()}>
          <PlayIcon size={20} fill="currentColor" aria-hidden />Jugar
        </button>
      </div>
    );
  }
  const running = status.state === "running";
  return (
    <button type="button" className="launch launch-stop" onClick={() => void call("cancel")}>
      {running ? <Square size={17} fill="currentColor" aria-hidden /> : <X size={19} aria-hidden />}
      {running ? "Detener" : "Cancelar"}
    </button>
  );
}

function Flight({ status, last, onLogs }: { status: Status; last?: string; onLogs(): void }) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, []);
  if (status.state === "running") {
    return (
      <div className="flight">
        <b className="flight-pct">{clock(now - status.since)}</b>
        <div className="flight-text"><strong>Minecraft en marcha</strong><span className="mono">{last ?? "Abriendo la ventana del juego"}</span></div>
        <Button kind="ghost" icon={Terminal} onClick={onLogs}>Registro</Button>
      </div>
    );
  }
  if (status.state !== "working") return null;
  const p = status.progress;
  const pct = Math.floor((p?.fraction ?? 0) * 100);
  return (
    <div className="flight">
      <b className="flight-pct">{pct}%</b>
      <div className="flight-text">
        <strong>{p?.label ?? "Preparando"}</strong>
        <span>{p && p.total > 100_000 ? `${size(p.done)} de ${size(p.total)}` : "Un momento"}</span>
        <div className="bar" role="progressbar" aria-label="Progreso" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
          <i style={{ transform: `scaleX(${(p?.fraction ?? 0).toFixed(4)})` }} />
        </div>
      </div>
    </div>
  );
}

/** Accesos directos: el último mundo y los servidores favoritos. */
function QuickJoin() {
  const { config, play } = useStore();
  const [world, setWorld] = useState<World | null>(null);
  const [pings, setPings] = useState<Record<string, ServerStatus | null>>({});
  const favorites = config.servers.filter((s) => s.favorite).slice(0, 3);
  const key = favorites.map((f) => f.address).join();
  const [, profile] = useProfile();
  const minor = Number(/^1\.(\d+)/.exec(profile.version)?.[1] ?? 99);

  useEffect(() => {
    let on = true;
    call<{ worlds: World[] }>("list_worlds").then((r) => on && setWorld(r.worlds[0] ?? null)).catch(() => {});
    return () => { on = false; };
  }, [config.active_profile]);
  useEffect(() => {
    let on = true;
    for (const address of key.split(",").filter(Boolean)) {
      call<ServerStatus>("ping_server", { address })
        .then((r) => on && setPings((p) => ({ ...p, [address]: r })))
        .catch(() => on && setPings((p) => ({ ...p, [address]: null })));
    }
    return () => { on = false; };
  }, [key]);

  if (!world && !favorites.length) return null;
  return (
    <div className="quick" aria-label="Entrar directamente">
      {world && minor >= 20 && (
        <button type="button" className="quick-card" onClick={() => void play({ world: world.folder })}>
          {world.icon ? <Thumb src={world.icon} name={world.name} size={34} /> : <span className="thumb" style={{ width: 34, height: 34 }}><Globe size={17} /></span>}
          <span><b>{world.name}</b><small>Continuar mundo</small></span>
        </button>
      )}
      {favorites.map((s) => {
        const p = pings[s.address];
        return (
          <button key={s.address} type="button" className="quick-card" onClick={() => void play({ server: s.address })}>
            <Thumb src={p?.icon} name={s.name} size={34} />
            <span>
              <b>{s.name}</b>
              <small>{p === undefined ? "Consultando" : p ? `${p.online.toLocaleString("es")} jugando` : "Sin respuesta"}</small>
            </span>
          </button>
        );
      })}
    </div>
  );
}
