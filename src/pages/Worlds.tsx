import { useCallback, useEffect, useState } from "react";
import { Archive, ArchiveRestore, FolderOpen, Globe, Play, RefreshCw, Trash2 } from "lucide-react";
import { Page } from "../components/Shell";
import { Button, Confirm, Empty, IconButton, Loading, PageHead, Thumb } from "../components/ui";
import { call } from "../lib/api";
import { ago, size } from "../lib/format";
import { attempt, useProfile, useStore } from "../lib/store";
import type { Backup, World } from "../lib/types";

export function Worlds() {
  const { toast, play } = useStore();
  const [name, profile] = useProfile();
  const [data, setData] = useState<{ worlds: World[]; backups: Backup[] } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [ask, setAsk] = useState<{ kind: "restore" | "delete"; backup: Backup } | null>(null);
  const load = useCallback(async () => {
    setData((await attempt(() => call<{ worlds: World[]; backups: Backup[] }>("list_worlds"))) ?? { worlds: [], backups: [] });
  }, [name]);
  useEffect(() => void load(), [load]);
  const direct = Number(/^1\.(\d+)/.exec(profile.version)?.[1] ?? 99) >= 20;

  return (
    <Page>
      <PageHead title="Mundos" note={<>Los del perfil <b>{name}</b>, con sus copias de seguridad.</>}>
        <Button icon={RefreshCw} onClick={() => void load()}>Actualizar</Button>
        <Button icon={FolderOpen} onClick={() => void attempt(() => call("open_folder", { folder: "backups", item: null }))}>Carpeta de copias</Button>
      </PageHead>
      {!data ? <Loading text="Leyendo tus mundos" /> : (
        <div className="split split-wide">
          <div className="list">
            {data.worlds.length === 0 && <Empty icon={Globe} title="Aún no hay mundos"><p>Crea uno en el juego y aparecerá aquí.</p></Empty>}
            {data.worlds.map((w) => (
              <article key={w.folder} className="row">
                <Thumb src={w.icon} name={w.name} size={56} />
                <div className="row-text">
                  <b>{w.name}</b>
                  <small>{w.mode}{w.version && ` · ${w.version}`} · {size(w.size)}</small>
                  <small>Jugado {ago(w.lastPlayed)}</small>
                </div>
                <IconButton icon={FolderOpen} label={`Abrir la carpeta de ${w.name}`} onClick={() => void attempt(() => call("open_folder", { folder: "saves", item: w.folder }))} />
                <Button
                  icon={Archive} busy={busy === w.folder}
                  onClick={async () => {
                    setBusy(w.folder);
                    if (await attempt(() => call("backup_world", { world: w.folder }))) toast(`Copia de «${w.name}» creada`, "ok");
                    setBusy(null);
                    void load();
                  }}
                >
                  Copiar
                </Button>
                {direct && <Button kind="primary" icon={Play} onClick={() => void play({ world: w.folder })}>Jugar</Button>}
              </article>
            ))}
          </div>
          <aside className="card installed">
            <div className="card-head"><h2>Copias de seguridad</h2></div>
            {data.backups.length === 0 && <Empty icon={Archive} title="Sin copias"><p>Haz una antes de instalar mods o cambiar de versión.</p></Empty>}
            {data.backups.map((b) => (
              <div key={b.file} className="mini">
                <span className="row-text">
                  <b>{b.world}</b>
                  <small>{new Date(b.created).toLocaleString("es", { dateStyle: "medium", timeStyle: "short" })} · {size(b.size)}</small>
                </span>
                <IconButton icon={ArchiveRestore} label={`Restaurar ${b.world}`} onClick={() => setAsk({ kind: "restore", backup: b })} />
                <IconButton icon={Trash2} label={`Borrar la copia de ${b.world}`} onClick={() => setAsk({ kind: "delete", backup: b })} />
              </div>
            ))}
          </aside>
        </div>
      )}
      {ask?.kind === "restore" && (
        <Confirm
          title={`Restaurar «${ask.backup.world}»`} confirm="Restaurar mundo" onClose={() => setAsk(null)}
          onConfirm={async () => {
            if (await attempt(() => call("restore_world", { file: ask.backup.file }))) toast("Mundo restaurado", "ok");
            void load();
          }}
        >
          <p>El mundo volverá a como estaba en la copia. Perderás lo que hayas hecho después.</p>
        </Confirm>
      )}
      {ask?.kind === "delete" && (
        <Confirm
          title="Borrar copia de seguridad" confirm="Borrar copia" danger onClose={() => setAsk(null)}
          onConfirm={async () => { await attempt(() => call("delete_backup", { file: ask.backup.file })); void load(); }}
        >
          <p>Se borrará la copia de «{ask.backup.world}». El mundo actual no cambia.</p>
        </Confirm>
      )}
    </Page>
  );
}
