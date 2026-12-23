import { useEffect, useState } from "react";
import Markdown from "react-markdown";
import { ExternalLink, Newspaper, RefreshCw, WifiOff } from "lucide-react";
import { Page } from "../components/Shell";
import { Button, Empty, Loading, PageHead } from "../components/ui";
import { call } from "../lib/api";
import { date } from "../lib/format";
import { useStore } from "../lib/store";
import type { News as Data } from "../lib/types";

export default function News() {
  const { news, version } = useStore();
  const [error, setError] = useState<string | null>(null);
  const load = () => {
    setError(null);
    call<Data>("news").then((n) => useStore.setState({ news: n })).catch((e) => setError(String(e)));
  };
  useEffect(load, []);
  const update = news?.items.find((i) => i.tag === news.update);
  const open = (url: string) => void call("open_url", { url });
  return (
    <Page>
      <PageHead title="Noticias" note={`Tienes AstroLauncher ${version}.`}>
        <Button icon={RefreshCw} onClick={load}>Actualizar</Button>
      </PageHead>
      {update && (
        <div className="notice">
          <p><b>{update.title}</b> ya está disponible.</p>
          <Button kind="primary" icon={ExternalLink} onClick={() => open(update.url)}>Descargar {update.tag}</Button>
        </div>
      )}
      {!news && (error ? <Empty icon={WifiOff} title="No se pudieron cargar las noticias"><p>{error}</p></Empty> : <Loading text="Cargando noticias" />)}
      {news?.items.length === 0 && <Empty icon={Newspaper} title="Aún no hay noticias" />}
      <div className="stack news">
        {news?.items.map((n) => (
          <article key={n.tag} className="card">
            <div className="card-head"><h2>{n.title}</h2><small>{date(n.date)}</small></div>
            <div className="prose">
              <Markdown
                disallowedElements={["img"]} unwrapDisallowed
                components={{ h1: "h3", h2: "h3", a: ({ href, children }) => <button type="button" className="link" onClick={() => href && open(href)}>{children}</button> }}
              >
                {n.body || "Sin descripción."}
              </Markdown>
            </div>
            <Button kind="ghost" icon={ExternalLink} onClick={() => open(n.url)}>Ver en GitHub</Button>
          </article>
        ))}
      </div>
    </Page>
  );
}
