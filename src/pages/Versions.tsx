import { useCallback, useEffect, useState } from "react";
import { FolderOpen, Layers, Trash2 } from "lucide-react";
import { Page } from "../components/Shell";
import { Button, Confirm, Empty, IconButton, Loading, PageHead } from "../components/ui";
import { call } from "../lib/api";
import { size } from "../lib/format";
import { attempt, useStore } from "../lib/store";
import type { InstalledVersion } from "../lib/types";

export function Versions() {
  const toast = useStore((s) => s.toast);
  const [list, setList] = useState<InstalledVersion[] | null>(null);
  const [remove, setRemove] = useState<InstalledVersion | null>(null);
  const load = useCallback(async () => setList((await attempt(() => call<InstalledVersion[]>("installed_versions"))) ?? []), []);
  useEffect(() => void load(), [load]);
  return (
    <Page>
      <PageHead title="Versiones" note={list?.length ? `${list.length} instaladas, ${size(list.reduce((n, v) => n + v.size, 0))} en total.` : "Las que tienes descargadas en este equipo."}>
        <Button icon={FolderOpen} onClick={() => void attempt(() => call("open_folder", { folder: "minecraft", item: "versions" }))}>Abrir carpeta</Button>
      </PageHead>
      <div className="list">
        {!list && <Loading text="Buscando versiones" />}
        {list?.length === 0 && <Empty icon={Layers} title="Nada descargado todavía"><p>Las versiones se instalan solas la primera vez que juegas.</p></Empty>}
        {list?.map((v) => (
          <article key={v.id} className="row">
            <div className="row-text">
              <b>{v.id}</b>
              <small>{v.base !== v.id ? `Basada en ${v.base} · ` : ""}{size(v.size)}</small>
            </div>
            {v.usedBy.length > 0 && <small className="used">La usa {v.usedBy.join(", ")}</small>}
            <IconButton icon={Trash2} label={`Borrar ${v.id}`} onClick={() => setRemove(v)} />
          </article>
        ))}
      </div>
      {remove && (
        <Confirm
          title={`Borrar ${remove.id}`} confirm="Borrar versión" danger onClose={() => setRemove(null)}
          onConfirm={async () => {
            await attempt(async () => { await call("delete_version", { id: remove.id }); toast(`${remove.id} borrada`, "ok"); });
            void load();
          }}
        >
          <p>{remove.usedBy.length ? `La usa ${remove.usedBy.join(", ")}: se descargará de nuevo al jugar. ` : ""}Tus mundos y mods no se tocan.</p>
        </Confirm>
      )}
    </Page>
  );
}
