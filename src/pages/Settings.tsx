import { useEffect, useState } from "react";
import { Coffee, FolderOpen, ImageIcon, MonitorDown, RotateCcw } from "lucide-react";
import { Page } from "../components/Shell";
import { Button, Field, Input, PageHead, Segmented, Slider, Switch } from "../components/ui";
import { call, pickAnyFile, pickFile, pickFolder } from "../lib/api";
import { attempt, mutate, useStore } from "../lib/store";
import type { Config } from "../lib/types";

const save = (patch: Partial<Config>) => mutate("save_settings", { patch });

export function Settings() {
  const { config, toast, version } = useStore();
  const [dir, setDir] = useState(config.minecraft_dir);
  const [java, setJava] = useState(config.java_path);
  const [found, setFound] = useState("");
  useEffect(() => setDir(config.minecraft_dir), [config.minecraft_dir]);
  // Los controles deslizantes se ven al momento y se guardan al soltarlos.
  const preview = (patch: Partial<Config>) => useStore.setState((s) => ({ config: { ...s.config, ...patch } }));
  return (
    <Page>
      <PageHead title="Ajustes" note={`AstroLauncher ${version}. Los cambios se guardan solos.`} />
      <section className="card stack">
        <h2>Aspecto</h2>
        <Field label="Tema">
          <Segmented label="Tema" value={config.theme} options={[{ value: "dark", label: "Noche" }, { value: "light", label: "Día" }]} onChange={(theme) => void save({ theme })} />
        </Field>
        <Field label="Fondo">
          <div className="inline">
            <Button
              icon={ImageIcon}
              onClick={async () => {
                const f = await pickFile("Elige un fondo", "Imagen", ["png", "jpg", "jpeg", "webp", "bmp"]);
                if (f) void save({ background_image: f });
              }}
            >
              Elegir imagen
            </Button>
            {config.background_image && <Button kind="ghost" icon={RotateCcw} onClick={() => void save({ background_image: "" })}>Volver al original</Button>}
          </div>
        </Field>
        <div className="grid-2">
          <Field label="Desenfoque"><Slider label="Desenfoque" value={config.bg_blur} min={0} max={12} step={0.5} onChange={(bg_blur) => preview({ bg_blur })} onCommit={() => void save({ bg_blur: config.bg_blur })} /></Field>
          <Field label="Brillo"><Slider label="Brillo" value={config.bg_dim} min={0.3} max={1} step={0.05} onChange={(bg_dim) => preview({ bg_dim })} onCommit={() => void save({ bg_dim: config.bg_dim })} /></Field>
        </div>
      </section>
      <section className="card stack">
        <h2>Juego</h2>
        <Field label="Al abrir Minecraft">
          <Segmented
            label="Al abrir Minecraft" value={config.close_action} onChange={(close_action) => void save({ close_action })}
            options={[{ value: "keep", label: "Mantener abierto" }, { value: "minimize", label: "Minimizar" }, { value: "close", label: "Cerrar el launcher" }]}
          />
        </Field>
        <Switch label="Mostrar primero las snapshots al elegir versión" checked={config.show_snapshots} onChange={(show_snapshots) => void save({ show_snapshots })} />
        <Field label="Carpeta de datos" hint="Aquí se guardan versiones, perfiles y mundos. Al cambiarla no se mueven los archivos.">
          <div className="inline">
            <Input className="mono" aria-label="Carpeta de datos" value={dir} onChange={(e) => setDir(e.target.value)} />
            {dir !== config.minecraft_dir && <Button kind="primary" onClick={() => void save({ minecraft_dir: dir })}>Guardar</Button>}
            <Button icon={FolderOpen} onClick={async () => { const d = await pickFolder("Carpeta de datos"); if (d) void save({ minecraft_dir: d }); }}>Elegir</Button>
          </div>
        </Field>
        <Field label="Java" hint={found || "Vacío: cada versión descarga y usa el Java que necesita. Es lo recomendado."}>
          <div className="inline">
            <Input className="mono" aria-label="Ruta de Java" value={java} placeholder="Automático" onChange={(e) => setJava(e.target.value)} />
            {java !== config.java_path && <Button kind="primary" onClick={() => void save({ java_path: java.trim() })}>Guardar</Button>}
            <Button icon={FolderOpen} onClick={async () => { const f = await pickAnyFile("Ejecutable de Java"); if (f) { setJava(f); void save({ java_path: f }); } }}>Elegir</Button>
            <Button icon={Coffee} onClick={() => void attempt(async () => setFound(await call<string>("test_java", { path: java })))}>Probar</Button>
          </div>
        </Field>
      </section>
      <section className="card inline">
        <Button icon={MonitorDown} onClick={() => void attempt(async () => toast(await call<string>("create_shortcut"), "ok"))}>Crear acceso directo en el Escritorio</Button>
      </section>
    </Page>
  );
}
