import { useState } from "react";
import { LogIn, LogOut } from "lucide-react";
import { Page } from "../components/Shell";
import { Face } from "../components/SkinView";
import { Button, Field, Input, PageHead } from "../components/ui";
import { call } from "../lib/api";
import { duration } from "../lib/format";
import { mutate, useStore } from "../lib/store";

export function Account() {
  const { config, skin, loadSkin, toast } = useStore();
  const [name, setName] = useState(config.username);
  const [client, setClient] = useState(config.ms_client_id);
  const [busy, setBusy] = useState(false);
  const acc = config.ms_account;
  const valid = /^[A-Za-z0-9_]{3,16}$/.test(name);
  return (
    <Page>
      <PageHead title="Cuenta" />
      <section className="card identity">
        <Face skin={skin} size={72} />
        <div className="row-text">
          <strong>{acc?.name ?? config.username}</strong>
          <span>{acc ? "Conectado con Microsoft" : "Jugando sin conexión"}</span>
          <small>{config.total_launches ? `${config.total_launches.toLocaleString("es")} partidas, ${duration(config.total_playtime_s)} en total` : "Aún no has jugado ninguna partida"}</small>
        </div>
        {acc && <Button kind="danger" icon={LogOut} onClick={() => void mutate("ms_logout", {}, "Sesión cerrada").then(loadSkin)}>Cerrar sesión</Button>}
      </section>
      <section className="card stack">
        <h2>Jugar sin conexión</h2>
        <p>Elige un nombre y juega en solitario, en red local o en servidores que no pidan cuenta.</p>
        <form
          className="inline"
          onSubmit={(e) => {
            e.preventDefault();
            void mutate("set_username", { name }, "Nombre guardado").then((ok) => { if (ok) void loadSkin(); });
          }}
        >
          <Input value={name} aria-label="Nombre de jugador" maxLength={16} aria-invalid={!valid} onChange={(e) => setName(e.target.value)} />
          <Button type="submit" kind={acc ? "soft" : "primary"} disabled={!valid || name === config.username}>Guardar nombre</Button>
        </form>
        {!valid && <small className="bad">Entre 3 y 16 letras, números o guiones bajos.</small>}
        {acc && <small>Se usará cuando cierres la sesión de Microsoft.</small>}
      </section>
      {!acc && (
        <section className="card stack">
          <h2>Cuenta de Microsoft</h2>
          <p>Necesaria para servidores oficiales como Hypixel y para cambiar tu skin y tu capa en línea.</p>
          <div>
            <Button
              kind="soft" icon={LogIn} busy={busy} disabled={!config.ms_ready}
              onClick={async () => {
                setBusy(true);
                toast("Continúa en el navegador que se acaba de abrir");
                if (await mutate("ms_login", {}, "Sesión iniciada")) void loadSkin();
                setBusy(false);
              }}
            >
              {busy ? "Esperando al navegador" : "Iniciar sesión con Microsoft"}
            </Button>
          </div>
          <details open={!config.ms_ready}>
            <summary>Client ID de Azure</summary>
            <Field label="Client ID" hint="Registra una app gratuita de tipo «móvil y escritorio» en portal.azure.com con la redirección http://localhost y el permiso de aka.ms/AppRegInfo.">
              <div className="inline">
                <Input className="mono" aria-label="Client ID" value={client} placeholder="00000000-0000-0000-0000-000000000000" onChange={(e) => setClient(e.target.value.trim())} />
                <Button disabled={client === config.ms_client_id} onClick={() => void mutate("save_settings", { patch: { ms_client_id: client } }, "Client ID guardado")}>Guardar</Button>
                <Button kind="ghost" onClick={() => void call("open_url", { url: "https://portal.azure.com/#view/Microsoft_AAD_RegisteredApps/ApplicationsListBlade" })}>Abrir Azure</Button>
              </div>
            </Field>
          </details>
        </section>
      )}
    </Page>
  );
}
