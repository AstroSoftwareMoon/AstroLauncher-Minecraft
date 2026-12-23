import { lazy, Suspense, useEffect } from "react";
import { Bug } from "lucide-react";
import { Sky } from "./components/Sky";
import { Sidebar, TitleBar, Toasts } from "./components/Shell";
import { Button, Modal } from "./components/ui";
import { useStore, type Page } from "./lib/store";
import { Play } from "./pages/Play";
import { Profiles } from "./pages/Profiles";
import { Catalog } from "./pages/Catalog";
import { Worlds } from "./pages/Worlds";
import { Servers } from "./pages/Servers";
import { Versions } from "./pages/Versions";
import { Skins } from "./pages/Skins";
import { Logs } from "./pages/Logs";
import { Account } from "./pages/Account";
import { Settings } from "./pages/Settings";

const News = lazy(() => import("./pages/News"));
const PAGES: Record<Page, React.ComponentType> = {
  play: Play, profiles: Profiles, catalog: Catalog, worlds: Worlds, servers: Servers, versions: Versions,
  skins: Skins, news: News, logs: Logs, account: Account, settings: Settings,
};

export function App() {
  const { ready, init, page, config } = useStore();
  useEffect(() => void init(), [init]);
  const theme = config?.theme;
  useEffect(() => {
    if (theme) document.documentElement.dataset.theme = theme;
  }, [theme]);
  if (!ready) return null;
  const Current = PAGES[page];
  return (
    <>
      <Sky />
      <TitleBar />
      <div className="layout">
        <Sidebar />
        <Suspense fallback={null}><Current key={page} /></Suspense>
      </div>
      <Crash />
      <Toasts />
    </>
  );
}

function Crash() {
  const { crash, go } = useStore();
  if (!crash) return null;
  const close = () => useStore.setState({ crash: null });
  return (
    <Modal
      title="Minecraft se cerró por un error" onClose={close}
      actions={
        <>
          <Button kind="ghost" onClick={close}>Cerrar</Button>
          <Button kind="primary" icon={Bug} onClick={() => { close(); go("logs"); }}>Ver el registro</Button>
        </>
      }
    >
      {crash.length ? (
        <ul className="advice">{crash.map((c) => <li key={c}>{c}</li>)}</ul>
      ) : (
        <p>No coincide con ningún error conocido. El registro tiene los detalles.</p>
      )}
    </Modal>
  );
}
