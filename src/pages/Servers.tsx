import { useEffect, useMemo, useState } from "react";
import { Pencil, Play, Plus, RefreshCw, SearchX, Star, Trash2 } from "lucide-react";
import { Page } from "../components/Shell";
import { Button, Confirm, Empty, Field, IconButton, Input, Modal, PageHead, SearchInput, Select, Thumb } from "../components/ui";
import { call } from "../lib/api";
import { mutate, useStore } from "../lib/store";
import type { Server, ServerStatus } from "../lib/types";

const FAVORITES = "Favoritos", ALL = "Todos";

export function Servers() {
  const { config, play } = useStore();
  const [group, setGroup] = useState(ALL);
  const [text, setText] = useState("");
  const [pings, setPings] = useState<Record<string, ServerStatus | null>>({});
  const [round, setRound] = useState(0);
  const [edit, setEdit] = useState<Server | "new" | null>(null);
  const [remove, setRemove] = useState<Server | null>(null);
  const addresses = config.servers.map((s) => s.address).join();
  const groups = [ALL, FAVORITES, ...new Set(config.servers.map((s) => s.category))];

  useEffect(() => {
    let on = true;
    const queue = addresses.split(",").filter(Boolean);
    const next = async () => {
      for (let a = queue.shift(); a && on; a = queue.shift()) {
        const address = a;
        const r = await call<ServerStatus>("ping_server", { address }).catch(() => null);
        if (on) setPings((p) => ({ ...p, [address]: r }));
      }
    };
    setPings({});
    for (let i = 0; i < 6; i++) void next();
    return () => { on = false; };
  }, [addresses, round]);

  const shown = useMemo(() => {
    const q = text.trim().toLowerCase();
    return config.servers
      .filter((s) => group === ALL || (group === FAVORITES ? s.favorite : s.category === group))
      .filter((s) => !q || s.name.toLowerCase().includes(q) || s.address.toLowerCase().includes(q))
      .sort((a, b) => Number(b.favorite) - Number(a.favorite));
  }, [config.servers, group, text]);

  return (
    <Page>
      <PageHead title="Servidores" note="Entra directamente con tu perfil activo.">
        <Button icon={RefreshCw} onClick={() => setRound(round + 1)}>Actualizar</Button>
        <Button kind="primary" icon={Plus} onClick={() => setEdit("new")}>Añadir servidor</Button>
      </PageHead>
      <div className="toolbar">
        <Select label="Categoría" value={group} options={groups.map((g) => ({ value: g, label: g }))} onChange={setGroup} />
        <SearchInput value={text} onChange={setText} placeholder="Buscar servidor" />
      </div>
      <div className="list">
        {shown.length === 0 && <Empty icon={SearchX} title="Ningún servidor coincide" />}
        {shown.map((s) => {
          const p = pings[s.address];
          return (
            <article key={s.address} className="row">
              <Thumb src={p?.icon} name={s.name} />
              <div className="row-text">
                <b>{s.name}</b>
                <p>{p?.motd || s.address}</p>
                <small className={p === null ? "bad" : ""}>
                  {p === undefined ? "Consultando" : p ? `${p.online.toLocaleString("es")} de ${p.max.toLocaleString("es")} jugadores · ${p.ms} ms` : "Sin respuesta"}
                </small>
              </div>
              <IconButton
                icon={Star} className={s.favorite ? "star on" : "star"} aria-pressed={s.favorite}
                label={s.favorite ? `Quitar ${s.name} de favoritos` : `Marcar ${s.name} como favorito`}
                onClick={() => void mutate("save_server", { server: { ...s, favorite: !s.favorite }, previous: s.address })}
              />
              <IconButton icon={Pencil} label={`Editar ${s.name}`} onClick={() => setEdit(s)} />
              <IconButton icon={Trash2} label={`Quitar ${s.name}`} onClick={() => setRemove(s)} />
              <Button icon={Play} onClick={() => void play({ server: s.address })}>Entrar</Button>
            </article>
          );
        })}
      </div>
      {edit && <ServerDialog server={edit === "new" ? null : edit} onClose={() => setEdit(null)} />}
      {remove && (
        <Confirm title={`Quitar «${remove.name}»`} confirm="Quitar servidor" danger onClose={() => setRemove(null)} onConfirm={() => mutate("delete_server", { address: remove.address })}>
          <p>Desaparecerá de tu lista. Puedes volver a añadirlo con {remove.address}.</p>
        </Confirm>
      )}
    </Page>
  );
}

function ServerDialog({ server, onClose }: { server: Server | null; onClose(): void }) {
  const [draft, setDraft] = useState<Server>(server ?? { name: "", address: "", category: "Otros", favorite: true });
  const submit = async () => {
    if (await mutate("save_server", { server: draft, previous: server?.address ?? null }, server ? "Servidor guardado" : "Servidor añadido")) onClose();
  };
  const input = (key: "name" | "address" | "category", label: string, placeholder: string) => (
    <Field label={label}>
      <Input aria-label={label} value={draft[key]} placeholder={placeholder} autoFocus={key === "name"} onChange={(e) => setDraft({ ...draft, [key]: e.target.value })} onKeyDown={(e) => e.key === "Enter" && void submit()} />
    </Field>
  );
  return (
    <Modal
      title={server ? "Editar servidor" : "Añadir servidor"} onClose={onClose}
      actions={<><Button kind="ghost" onClick={onClose}>Cancelar</Button><Button kind="primary" onClick={() => void submit()}>{server ? "Guardar servidor" : "Añadir servidor"}</Button></>}
    >
      {input("name", "Nombre", "Mi servidor")}
      {input("address", "Dirección", "mc.ejemplo.net")}
      {input("category", "Categoría", "SMP")}
    </Modal>
  );
}
