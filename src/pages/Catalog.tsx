import { useCallback, useEffect, useRef, useState } from "react";
import { Check, Download, ExternalLink, FolderOpen, PackageOpen, PackageSearch, RefreshCw, Trash2, WifiOff } from "lucide-react";
import { Page } from "../components/Shell";
import { Button, Empty, IconButton, Loading, PageHead, SearchInput, Segmented, Select, Switch, Thumb } from "../components/ui";
import { call } from "../lib/api";
import { count, size } from "../lib/format";
import { attempt, mutate, useProfile, useStore } from "../lib/store";
import type { Hit, Identity, Kind, LocalItem, World } from "../lib/types";
import { importModpack } from "./Profiles";

const KINDS: { value: Kind; label: string }[] = [
  { value: "mod", label: "Mods" },
  { value: "modpack", label: "Modpacks" },
  { value: "resourcepack", label: "Texturas" },
  { value: "shader", label: "Shaders" },
  { value: "datapack", label: "Data packs" },
];
const SORTS = [
  { value: "relevance", label: "Relevancia" },
  { value: "downloads", label: "Más descargados" },
  { value: "updated", label: "Actualizados" },
  { value: "newest", label: "Nuevos" },
];
const MODDED = ["Fabric", "Quilt", "Forge", "NeoForge"];

export function Catalog() {
  const { toast, manifest } = useStore();
  const [name, profile] = useProfile();
  const version = profile.version || manifest?.latest.release || "";
  const [kind, setKind] = useState<Kind>("mod");
  const [text, setText] = useState("");
  const [sort, setSort] = useState("downloads");
  const [hits, setHits] = useState<Hit[] | null>(null);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<Set<string>>(new Set());
  const [items, setItems] = useState<LocalItem[]>([]);
  const [known, setKnown] = useState<Record<string, Identity>>({});
  const [recent, setRecent] = useState<Set<string>>(new Set());
  const [worlds, setWorlds] = useState<World[]>([]);
  const [world, setWorld] = useState("");
  const [updating, setUpdating] = useState(false);
  const request = useRef(0);

  const search = useCallback(async (offset: number) => {
    const id = ++request.current;
    if (!offset) setHits(null);
    setError(null);
    try {
      const res = await call<{ hits: Hit[]; total_hits: number }>("search_content", {
        query: { text: text.trim(), kind, version, loader: profile.loader, sort, offset },
      });
      if (id !== request.current) return;
      setHits((h) => (offset ? [...(h ?? []), ...res.hits] : res.hits));
      setTotal(res.total_hits);
    } catch (e) {
      if (id === request.current) setError(String(e));
    }
  }, [text, kind, version, profile.loader, sort]);
  useEffect(() => {
    const t = setTimeout(() => void search(0), text ? 350 : 0);
    return () => clearTimeout(t);
  }, [search, text]);

  const args = { kind, world: kind === "datapack" ? world || null : null };
  const refresh = useCallback(async () => {
    const list = await call<LocalItem[]>("list_content", { kind, world: kind === "datapack" ? world || null : null }).catch(() => []);
    setItems(list);
    if (kind === "mod" && list.length) {
      call<Record<string, Identity>>("identify_content").then(setKnown).catch(() => {});
    }
  }, [kind, world, name]);
  useEffect(() => { setItems([]); setRecent(new Set()); void refresh(); }, [refresh]);
  useEffect(() => {
    if (kind !== "datapack") return;
    call<{ worlds: World[] }>("list_worlds").then((r) => {
      setWorlds(r.worlds);
      setWorld((w) => (r.worlds.some((x) => x.folder === w) ? w : r.worlds[0]?.folder ?? ""));
    }).catch(() => {});
  }, [kind, name]);

  const installed = new Set([...recent, ...items.map((i) => known[i.file]?.project).filter(Boolean)]);
  const blocked = kind === "mod" && !MODDED.includes(profile.loader);
  const install = async (hit: Hit) => {
    if (kind === "modpack") return importModpack({ project: hit.project_id });
    setBusy((b) => new Set(b).add(hit.project_id));
    await attempt(async () => {
      const r = await call<{ installed: string[]; warnings: string[] }>("install_content", { project: hit.project_id, ...args });
      const deps = r.installed.length - 1;
      toast(`${hit.title} instalado${deps ? ` con ${deps} ${deps === 1 ? "dependencia" : "dependencias"}` : ""}`, "ok");
      r.warnings.forEach((w) => toast(w));
      setRecent((s) => new Set(s).add(hit.project_id));
      await refresh();
    });
    setBusy((b) => { const n = new Set(b); n.delete(hit.project_id); return n; });
  };
  const change = (cmd: string, file: string) => attempt(() => call(cmd, { ...args, file })).then(refresh);

  return (
    <Page>
      <PageHead
        title="Catálogo"
        note={kind === "modpack" ? "Cada modpack se instala en un perfil nuevo." : <>Se instala en <b>{name}</b>, {version} {profile.loader}. Contenido de Modrinth.</>}
      >
        {kind !== "modpack" && kind !== "datapack" && (
          <Button icon={FolderOpen} onClick={() => void attempt(() => call("open_folder", { folder: { mod: "mods", resourcepack: "resourcepacks", shader: "shaderpacks" }[kind], item: null }))}>
            Abrir carpeta
          </Button>
        )}
      </PageHead>
      <div className="toolbar">
        <Segmented label="Tipo de contenido" value={kind} options={KINDS} onChange={setKind} />
        <SearchInput value={text} onChange={setText} placeholder="Buscar en Modrinth" />
        <Select label="Orden" value={sort} options={SORTS} onChange={setSort} />
      </div>
      {blocked && (
        <div className="notice">
          <p><b>{name}</b> usa {profile.loader}, que no carga mods. Cambia a Fabric para poder instalarlos.</p>
          <Button kind="primary" onClick={() => void mutate("save_profile", { name, profile: { ...profile, version, loader: "Fabric", loader_version: "" }, rename: null }, "Perfil cambiado a Fabric")}>
            Usar Fabric
          </Button>
        </div>
      )}
      <div className={kind === "modpack" ? "" : "split split-wide"}>
        <div className="list">
          {error ? (
            <Empty icon={WifiOff} title="No se pudo cargar el catálogo">
              <p>{error}</p><Button icon={RefreshCw} onClick={() => void search(0)}>Reintentar</Button>
            </Empty>
          ) : !hits ? <Loading text="Buscando" /> : hits.length === 0 ? (
            <Empty icon={PackageSearch} title="Sin resultados"><p>Nada coincide{text ? ` con «${text}»` : ""} para {version}. Prueba con otra búsqueda o versión.</p></Empty>
          ) : hits.map((h) => (
            <article key={h.project_id} className="row">
              <Thumb src={h.icon_url} name={h.title} />
              <div className="row-text">
                <b>{h.title}</b>
                <p>{h.description}</p>
                <small>{count(h.downloads)} descargas · {h.author}</small>
              </div>
              <IconButton icon={ExternalLink} label={`Ver ${h.title} en Modrinth`} onClick={() => void call("open_url", { url: `https://modrinth.com/project/${h.project_id}` })} />
              {installed.has(h.project_id) ? (
                <Button icon={Check} disabled>Instalado</Button>
              ) : (
                <Button
                  kind="soft" icon={Download} busy={busy.has(h.project_id)}
                  disabled={blocked || (kind === "datapack" && !world)} onClick={() => void install(h)}
                >
                  Instalar
                </Button>
              )}
            </article>
          ))}
          {!error && hits && hits.length > 0 && hits.length < total && (
            <Button className="more" onClick={() => void search(hits.length)}>Cargar más</Button>
          )}
        </div>
        {kind !== "modpack" && (
          <aside className="card installed">
            <div className="card-head">
              <h2>Instalados</h2>
              {kind === "mod" && items.length > 0 && !blocked && (
                <Button
                  icon={RefreshCw} busy={updating}
                  onClick={async () => {
                    setUpdating(true);
                    const r = await attempt(() => call<string[]>("update_mods"));
                    if (r) toast(r.length ? `${r.length} ${r.length === 1 ? "mod actualizado" : "mods actualizados"}` : "Todos los mods están al día", "ok");
                    await refresh();
                    setUpdating(false);
                  }}
                >
                  Actualizar
                </Button>
              )}
            </div>
            {kind === "datapack" && (worlds.length ? (
              <Select label="Mundo" value={world} options={worlds.map((w) => ({ value: w.folder, label: w.name }))} onChange={setWorld} />
            ) : <Empty icon={PackageOpen} title="Aún no hay mundos"><p>Los data packs se instalan dentro de un mundo. Crea uno en el juego.</p></Empty>)}
            {items.length === 0 && (kind !== "datapack" || worlds.length > 0) && (
              <Empty icon={PackageOpen} title="Nada instalado"><p>Lo que instales aparecerá aquí.</p></Empty>
            )}
            {items.map((i) => {
              const id = known[i.file];
              const label = id?.title ?? i.name;
              return (
                <div key={i.file} className={`mini ${i.enabled ? "" : "off"}`}>
                  {kind === "mod" && <Thumb src={id?.icon} name={label} size={30} />}
                  <span className="row-text"><b title={i.file}>{label}</b><small>{id?.version ?? (i.size ? size(i.size) : "Carpeta")}</small></span>
                  <Switch hideLabel label={`Activar ${label}`} checked={i.enabled} onChange={() => void change("toggle_content", i.file)} />
                  <IconButton icon={Trash2} label={`Borrar ${label}`} onClick={() => void change("remove_content", i.file)} />
                </div>
              );
            })}
          </aside>
        )}
      </div>
    </Page>
  );
}
