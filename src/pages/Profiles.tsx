import { useEffect, useMemo, useState } from "react";
import { Copy, Download, FolderOpen, PackageOpen, Plus, Save, Trash2 } from "lucide-react";
import { Page } from "../components/Shell";
import { Button, Confirm, Field, Input, Modal, PageHead, Segmented, Select, Slider, Switch } from "../components/ui";
import { VersionPicker } from "../components/VersionPicker";
import { call, pickFile, pickSave } from "../lib/api";
import { ago, duration } from "../lib/format";
import { attempt, mutate, useProfile, useStore } from "../lib/store";
import { LOADERS, type Config, type Loader, type Profile } from "../lib/types";

export async function importModpack(args: { project?: string; file?: string }) {
  const { setConfig, toast, go } = useStore.getState();
  go("play");
  const config = await attempt(() => call<Config>("install_modpack", { project: args.project ?? null, file: args.file ?? null }));
  if (config) {
    setConfig(config);
    toast(`Modpack instalado en el perfil «${config.active_profile}»`, "ok");
  }
}

export function Profiles() {
  const config = useStore((s) => s.config);
  const [name, profile] = useProfile();
  const [dialog, setDialog] = useState<"new" | "copy" | null>(null);
  return (
    <Page>
      <PageHead title="Perfiles" note="Cada perfil guarda su versión, mods, mundos y ajustes por separado.">
        <Button
          icon={PackageOpen}
          onClick={async () => {
            const file = await pickFile("Elige un modpack de Modrinth", "Modpack de Modrinth", ["mrpack"]);
            if (file) void importModpack({ file });
          }}
        >
          Importar .mrpack
        </Button>
        <Button kind="primary" icon={Plus} onClick={() => setDialog("new")}>Nuevo perfil</Button>
      </PageHead>
      <div className="split">
        <div className="list" role="group" aria-label="Tus perfiles">
          {Object.entries(config.profiles).map(([key, p]) => (
            <button key={key} type="button" className="row row-pick" aria-pressed={key === name} onClick={() => void mutate("select_profile", { name: key })}>
              <span className="row-text">
                <b>{key}</b>
                <small>{p.version || "Última versión"} · {p.loader}</small>
                <small>{p.playtime_seconds ? `${duration(p.playtime_seconds)}, ${ago(p.last_played)}` : "Sin estrenar"}</small>
              </span>
            </button>
          ))}
        </div>
        <Editor key={name} name={name} profile={profile} onCopy={() => setDialog("copy")} />
      </div>
      {dialog && <NameDialog copy={dialog === "copy" ? name : null} onClose={() => setDialog(null)} />}
    </Page>
  );
}

function NameDialog({ copy, onClose }: { copy: string | null; onClose(): void }) {
  const latest = useStore((s) => s.manifest?.latest.release ?? "");
  const [name, setName] = useState(copy ? `${copy} copia` : "");
  const [version, setVersion] = useState(latest);
  const [loader, setLoader] = useState<Loader>("Vanilla");
  const [busy, setBusy] = useState(false);
  const submit = async () => {
    setBusy(true);
    const ok = copy
      ? await mutate("duplicate_profile", { name: copy, newName: name }, "Perfil duplicado")
      : await mutate("create_profile", { name, version, loader }, "Perfil creado");
    setBusy(false);
    if (ok) onClose();
  };
  return (
    <Modal
      title={copy ? `Duplicar «${copy}»` : "Nuevo perfil"} onClose={onClose}
      actions={
        <>
          <Button kind="ghost" onClick={onClose}>Cancelar</Button>
          <Button kind="primary" busy={busy} disabled={!name.trim() || (!copy && !version)} onClick={() => void submit()}>
            {copy ? "Duplicar" : "Crear perfil"}
          </Button>
        </>
      }
    >
      <Field label="Nombre" hint={copy ? "Copia mods, configuración, texturas y shaders. Los mundos se quedan en el original." : undefined}>
        <Input value={name} autoFocus maxLength={40} aria-label="Nombre" onChange={(e) => setName(e.target.value)} onKeyDown={(e) => e.key === "Enter" && name.trim() && void submit()} />
      </Field>
      {!copy && (
        <div className="grid-2">
          <Field label="Versión"><VersionPicker value={version} onChange={setVersion} /></Field>
          <Field label="Loader"><Select<Loader> label="Loader" value={loader} options={LOADERS.map((l) => ({ value: l, label: l }))} onChange={setLoader} /></Field>
        </div>
      )}
    </Modal>
  );
}

function Editor({ name, profile, onCopy }: { name: string; profile: Profile; onCopy(): void }) {
  const ram = useStore((s) => s.ram);
  const [draft, setDraft] = useState(profile);
  const [title, setTitle] = useState(name);
  const [remove, setRemove] = useState(false);
  const [files, setFiles] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [builds, setBuilds] = useState<string[]>([]);
  const set = (patch: Partial<Profile>) => setDraft((d) => ({ ...d, ...patch }));
  const dirty = title !== name || JSON.stringify(draft) !== JSON.stringify(profile);
  useEffect(() => setDraft(profile), [profile]);
  useEffect(() => {
    let on = true;
    setBuilds([]);
    if (draft.version && draft.loader !== "Vanilla" && draft.loader !== "OptiFine") {
      call<string[]>("loader_versions", { loader: draft.loader, version: draft.version })
        .then((b) => on && setBuilds(b)).catch(() => {});
    }
    return () => { on = false; };
  }, [draft.version, draft.loader]);
  const max = Math.max(4, ram);
  const advice = useMemo(() => {
    if (draft.ram_gb > ram * 0.75) return `Tu equipo tiene ${ram} GB. Deja memoria libre para el sistema.`;
    if (draft.loader !== "Vanilla" && draft.ram_gb < 4) return "Con mods se recomiendan al menos 4 GB.";
    return `De ${ram} GB disponibles.`;
  }, [draft.ram_gb, draft.loader, ram]);

  return (
    <div className="card editor">
      <Field label="Nombre"><Input value={title} maxLength={40} aria-label="Nombre" onChange={(e) => setTitle(e.target.value)} /></Field>
      <div className="grid-3">
        <Field label="Versión"><VersionPicker value={draft.version} onChange={(version) => set({ version, loader_version: "" })} /></Field>
        <Field label="Loader">
          <Select<Loader> label="Loader" value={draft.loader} options={LOADERS.map((l) => ({ value: l, label: l }))} onChange={(loader) => set({ loader, loader_version: "" })} />
        </Field>
        <Field label="Versión del loader">
          <Select
            label="Versión del loader" value={draft.loader_version} disabled={!builds.length && !draft.loader_version}
            options={[{ value: "", label: "Automática" }, ...[...new Set([...builds, draft.loader_version].filter(Boolean))].map((b) => ({ value: b, label: b }))]}
            onChange={(loader_version) => set({ loader_version })}
          />
        </Field>
      </div>
      <Field label={`Memoria: ${draft.ram_gb} GB`} hint={advice}>
        <Slider label="Memoria en GB" value={draft.ram_gb} min={1} max={max} onChange={(ram_gb) => set({ ram_gb })} />
      </Field>
      <Field label="Optimización de Java">
        <Segmented
          label="Optimización de Java" value={draft.jvm_preset} onChange={(jvm_preset) => set({ jvm_preset })}
          options={[{ value: "g1", label: "Rendimiento" }, { value: "aikar", label: "Modpacks grandes" }, { value: "none", label: "Ninguna" }]}
        />
      </Field>
      <Field label="Ventana del juego">
        <div className="inline">
          <Input type="number" aria-label="Ancho" value={draft.width} min={320} onChange={(e) => set({ width: Number(e.target.value) })} />
          <span>×</span>
          <Input type="number" aria-label="Alto" value={draft.height} min={240} onChange={(e) => set({ height: Number(e.target.value) })} />
          <Switch label="Pantalla completa" checked={draft.fullscreen} onChange={(fullscreen) => set({ fullscreen })} />
        </div>
      </Field>
      <details>
        <summary>Argumentos avanzados</summary>
        <Field label="Argumentos de Java"><Input className="mono" value={draft.jvm_args} placeholder="-Dejemplo=1" aria-label="Argumentos de Java" onChange={(e) => set({ jvm_args: e.target.value })} /></Field>
        <Field label="Argumentos del juego"><Input className="mono" value={draft.game_args} aria-label="Argumentos del juego" onChange={(e) => set({ game_args: e.target.value })} /></Field>
      </details>
      <div className="editor-actions">
        <Button kind="primary" icon={Save} disabled={!dirty} onClick={() => void mutate("save_profile", { name, profile: draft, rename: title }, "Cambios guardados")}>
          Guardar
        </Button>
        <Button icon={FolderOpen} onClick={() => void attempt(() => call("open_folder", { folder: "profile", item: null }))}>Carpeta</Button>
        <Button icon={Copy} onClick={onCopy}>Duplicar</Button>
        <Button
          icon={Download} busy={exporting}
          onClick={async () => {
            const dest = await pickSave("Exportar perfil", `${name}.zip`, "Archivo ZIP", "zip");
            if (!dest) return;
            setExporting(true);
            await attempt(async () => {
              await call("export_profile", { name, dest });
              useStore.getState().toast("Perfil exportado", "ok");
            });
            setExporting(false);
          }}
        >
          Exportar
        </Button>
        <Button kind="danger" icon={Trash2} onClick={() => setRemove(true)}>Eliminar</Button>
      </div>
      {remove && (
        <Confirm
          title={`Eliminar «${name}»`} confirm="Eliminar perfil" danger onClose={() => setRemove(false)}
          onConfirm={() => mutate("delete_profile", { name, deleteFiles: files }, "Perfil eliminado")}
        >
          <p>{files ? "Se borrarán también sus mundos, mods y copias de seguridad. No se puede deshacer." : "Sus mundos y mods se conservarán en el disco."}</p>
          <Switch label="Borrar también sus archivos" checked={files} onChange={setFiles} />
        </Confirm>
      )}
    </div>
  );
}
