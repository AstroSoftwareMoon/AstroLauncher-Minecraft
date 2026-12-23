import { useMemo, useRef, useState } from "react";
import { useVirtualizer } from "@tanstack/react-virtual";
import { Check, ChevronDown, RefreshCw, SearchX, WifiOff } from "lucide-react";
import { date } from "../lib/format";
import { useStore } from "../lib/store";
import type { ManifestVersion } from "../lib/types";
import { Button, Empty, Loading, Popover, SearchInput, Segmented } from "./ui";

type Filter = "release" | "snapshot" | "old";
const FILTERS: { value: Filter; label: string }[] = [
  { value: "release", label: "Estables" },
  { value: "snapshot", label: "Snapshots" },
  { value: "old", label: "Clásicas" },
];
const kindOf = (v: ManifestVersion): Filter =>
  v.type === "release" || v.type === "snapshot" ? v.type : "old";

export function VersionPicker({ value, onChange, className = "", disabled }: {
  value: string; onChange(v: string): void; className?: string; disabled?: boolean;
}) {
  const latest = useStore((s) => s.manifest?.latest.release);
  const [open, setOpen] = useState(false);
  const btn = useRef<HTMLButtonElement>(null);
  return (
    <>
      <button
        ref={btn} type="button" className={`select ${className}`} disabled={disabled}
        aria-haspopup="dialog" aria-expanded={open} onClick={() => setOpen(!open)}
      >
        <span className="select-value">
          {value || latest || "Elegir"}
          {value && value === latest && <small>más reciente</small>}
        </span>
        <ChevronDown size={16} aria-hidden />
      </button>
      {open && btn.current && (
        <Popover anchor={btn.current} onClose={() => setOpen(false)} width={360} label="Versión de Minecraft">
          <VersionList value={value} onPick={(v) => { setOpen(false); btn.current?.focus(); onChange(v); }} />
        </Popover>
      )}
    </>
  );
}

function VersionList({ value, onPick }: { value: string; onPick(v: string): void }) {
  const { manifest, manifestError, loadManifest } = useStore();
  const snapshots = useStore((s) => s.config.show_snapshots);
  const current = manifest?.versions.find((v) => v.id === value);
  const [filter, setFilter] = useState<Filter>(current ? kindOf(current) : snapshots ? "snapshot" : "release");
  const [query, setQuery] = useState("");
  const scroller = useRef<HTMLDivElement>(null);
  // Al buscar se miran todas las versiones, sin importar la pestaña.
  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (manifest?.versions ?? []).filter((v) => (q ? v.id.toLowerCase().includes(q) : kindOf(v) === filter));
  }, [manifest, query, filter]);
  const virtual = useVirtualizer({
    count: rows.length, getScrollElement: () => scroller.current, estimateSize: () => 42, overscan: 8,
  });

  if (!manifest) {
    return manifestError ? (
      <Empty icon={WifiOff} title="Catálogo no disponible">
        <p>{manifestError}</p>
        <Button icon={RefreshCw} onClick={() => void loadManifest()}>Reintentar</Button>
      </Empty>
    ) : <Loading text="Cargando versiones" />;
  }
  return (
    <div className="version-list">
      <SearchInput value={query} onChange={setQuery} placeholder="Buscar versión" autoFocus />
      {!query && <Segmented value={filter} options={FILTERS} onChange={setFilter} label="Tipo de versión" />}
      <div ref={scroller} className="version-rows">
        {rows.length === 0 && <Empty icon={SearchX} title={`No existe la versión «${query}»`} />}
        <div style={{ height: virtual.getTotalSize(), position: "relative" }}>
          {virtual.getVirtualItems().map((row) => {
            const v = rows[row.index];
            return (
              <button
                key={v.id} type="button" className="option" aria-pressed={v.id === value}
                style={{ position: "absolute", top: 0, left: 0, right: 0, height: 40, transform: `translateY(${row.start}px)` }}
                onClick={() => onPick(v.id)}
              >
                <span>{v.id}</span>
                <small>{date(v.releaseTime)}</small>
                {v.id === value && <Check size={15} aria-hidden />}
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}
