import { useEffect, useState } from "react";
import { Download, ImageUp, Search, Upload } from "lucide-react";
import { Page } from "../components/Shell";
import { SkinView } from "../components/SkinView";
import { Button, Field, Input, PageHead, Segmented } from "../components/ui";
import { call, pickFile, pickSave } from "../lib/api";
import { attempt, mutate, useStore } from "../lib/store";
import type { Cape } from "../lib/types";

const POPULAR = ["Notch", "jeb_", "Dinnerbone", "Grumm", "Technoblade", "Dream", "CaptainSparklez", "DanTDM", "Ph1LzA", "Ranboo", "Tubbo", "Quackity"];

export function Skins() {
  const { config, skin, toast } = useStore();
  const [name, setName] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [capes, setCapes] = useState<Cape[]>([]);
  const online = !!config.ms_account;
  useEffect(() => {
    if (online) void attempt(() => call<Cape[]>("list_capes")).then((c) => setCapes(c ?? []));
    else setCapes([]);
  }, [online]);

  const apply = async (cmd: string, args: Record<string, unknown>, tag: string) => {
    setBusy(tag);
    const url = await attempt(() => call<string>(cmd, args));
    if (url) {
      useStore.setState({ skin: url });
      toast("Skin lista para tu próxima partida", "ok");
    }
    setBusy(null);
  };
  const setCape = async (id: string | null) => {
    if ((await attempt(() => call("set_cape", { id }).then(() => true)))) {
      setCapes((c) => c.map((x) => ({ ...x, active: x.id === id })));
    }
  };

  return (
    <Page>
      <PageHead title="Skins" note={online ? "Súbela a tu cuenta para que la vean todos." : "Se verá dentro del juego aunque juegues sin conexión."} />
      <div className="skins">
        <div className="card skin-stage">
          <SkinView skin={skin} slim={config.skin_variant === "slim"} cape={capes.find((c) => c.active)?.url} width={300} height={420} interactive walking />
          <Segmented
            label="Modelo de brazos" value={config.skin_variant}
            options={[{ value: "classic", label: "Brazos anchos" }, { value: "slim", label: "Brazos finos" }]}
            onChange={(skin_variant) => void mutate("save_settings", { patch: { skin_variant } })}
          />
        </div>
        <div className="stack">
          <section className="card stack">
            <Field label="Copiar la skin de un jugador">
              <form className="inline" onSubmit={(e) => { e.preventDefault(); if (name.trim()) void apply("skin_from_player", { name: name.trim() }, "name"); }}>
                <Input value={name} placeholder="Nombre de Minecraft" aria-label="Nombre de Minecraft" onChange={(e) => setName(e.target.value)} />
                <Button type="submit" kind="primary" icon={Search} busy={busy === "name"} disabled={!name.trim()}>Usar skin</Button>
              </form>
            </Field>
            <div className="chips">
              {POPULAR.map((p) => (
                <button key={p} type="button" className="chip" disabled={!!busy} onClick={() => void apply("skin_from_player", { name: p }, p)}>{p}</button>
              ))}
            </div>
          </section>
          <section className="card inline">
            <Button
              icon={ImageUp}
              onClick={async () => {
                const path = await pickFile("Elige una skin", "Imagen PNG", ["png"]);
                if (path) void apply("skin_from_file", { path }, "file");
              }}
            >
              Abrir un PNG
            </Button>
            <Button
              icon={Download}
              onClick={async () => {
                const dest = await pickSave("Guardar skin", "skin.png", "Imagen PNG", "png");
                if (dest) void attempt(async () => { await call("export_skin", { dest }); toast("Skin guardada", "ok"); });
              }}
            >
              Guardar PNG
            </Button>
            {online && (
              <Button
                kind="primary" icon={Upload} busy={busy === "upload"}
                onClick={async () => {
                  setBusy("upload");
                  await attempt(async () => { await call("upload_skin"); toast("Skin subida a tu cuenta", "ok"); });
                  setBusy(null);
                }}
              >
                Subir a mi cuenta
              </Button>
            )}
          </section>
          {capes.length > 0 && (
            <section className="card stack">
              <h2>Tus capas</h2>
              <div className="chips">
                <button type="button" className="chip" aria-pressed={!capes.some((c) => c.active)} onClick={() => void setCape(null)}>Sin capa</button>
                {capes.map((c) => <button key={c.id} type="button" className="chip" aria-pressed={c.active} onClick={() => void setCape(c.id)}>{c.name}</button>)}
              </div>
            </section>
          )}
        </div>
      </div>
    </Page>
  );
}
