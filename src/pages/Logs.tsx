import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useVirtualizer } from "@tanstack/react-virtual";
import { ClipboardCopy, Lightbulb, RefreshCw, ScrollText } from "lucide-react";
import { Page } from "../components/Shell";
import { Button, Empty, PageHead, SearchInput, Segmented, Select } from "../components/ui";
import { call } from "../lib/api";
import { attempt, useProfile, useStore } from "../lib/store";
import type { LogLine } from "../lib/types";

const LIVE = "live";

export function Logs() {
  const { logs, status, toast } = useStore();
  const [name] = useProfile();
  const [files, setFiles] = useState<string[]>([]);
  const [source, setSource] = useState(status.state === "running" || logs.length ? LIVE : "");
  const [saved, setSaved] = useState<{ lines: LogLine[]; advice: string[] }>({ lines: [], advice: [] });
  const [level, setLevel] = useState<"all" | "problems">("all");
  const [text, setText] = useState("");
  const scroller = useRef<HTMLDivElement>(null);
  const stick = useRef(true);

  const load = useCallback(async () => {
    const list = await call<string[]>("list_logs").catch(() => []);
    setFiles(list);
    setSource((s) => s || list[0] || LIVE);
  }, [name]);
  useEffect(() => void load(), [load]);
  useEffect(() => {
    stick.current = true;
    if (!source || source === LIVE) return;
    void attempt(() => call<typeof saved>("read_log", { name: source })).then((r) => setSaved(r ?? { lines: [], advice: [] }));
  }, [source]);

  const lines = source === LIVE ? logs : saved.lines;
  const shown = useMemo(() => {
    const q = text.trim().toLowerCase();
    return lines.filter((l) => (level === "all" || l.level !== "info") && (!q || l.text.toLowerCase().includes(q)));
  }, [lines, level, text]);
  const virtual = useVirtualizer({ count: shown.length, getScrollElement: () => scroller.current, estimateSize: () => 20, overscan: 20 });
  useEffect(() => {
    if (stick.current && shown.length) virtual.scrollToIndex(shown.length - 1, { align: "end" });
  }, [shown, virtual]);

  return (
    <Page className="page-fixed">
      <PageHead title="Registros" note={<>Lo que cuenta Minecraft en el perfil <b>{name}</b>.</>}>
        <Button icon={RefreshCw} onClick={() => void load()}>Actualizar</Button>
        <Button
          icon={ClipboardCopy} disabled={!shown.length}
          onClick={() => void attempt(async () => { await navigator.clipboard.writeText(shown.map((l) => l.text).join("\n")); toast("Registro copiado", "ok"); })}
        >
          Copiar
        </Button>
      </PageHead>
      <div className="toolbar">
        <Select
          label="Registro" value={source} placeholder="Elegir"
          options={[{ value: LIVE, label: "Partida actual" }, ...files.map((f) => ({ value: f, label: f === "logs/latest.log" ? "Última partida" : f.replace("crash-reports/", "") }))]}
          onChange={setSource}
        />
        <SearchInput value={text} onChange={setText} placeholder="Buscar en el registro" />
        <Segmented label="Nivel" value={level} options={[{ value: "all", label: "Todo" }, { value: "problems", label: "Solo problemas" }]} onChange={setLevel} />
      </div>
      {source !== LIVE && saved.advice.map((a) => <div key={a} className="notice"><Lightbulb size={18} aria-hidden /><p>{a}</p></div>)}
      <div
        ref={scroller} className="card console" tabIndex={0} aria-label="Contenido del registro"
        onScroll={(e) => { const t = e.currentTarget; stick.current = t.scrollHeight - t.scrollTop - t.clientHeight < 40; }}
      >
        {shown.length === 0 ? (
          <Empty icon={ScrollText} title={lines.length ? "Ninguna línea coincide" : "Todavía no hay nada"}><p>{lines.length ? "" : "El registro aparece cuando abres el juego."}</p></Empty>
        ) : (
          <div style={{ height: virtual.getTotalSize(), position: "relative" }}>
            {virtual.getVirtualItems().map((r) => (
              <div key={r.key} ref={virtual.measureElement} data-index={r.index} className={`log log-${shown[r.index].level}`} style={{ transform: `translateY(${r.start}px)` }}>
                {shown[r.index].text}
              </div>
            ))}
          </div>
        )}
      </div>
    </Page>
  );
}
