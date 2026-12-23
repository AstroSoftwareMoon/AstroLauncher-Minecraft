import {
  useEffect, useId, useLayoutEffect, useRef, useState,
  type ButtonHTMLAttributes, type InputHTMLAttributes, type KeyboardEvent, type ReactNode,
} from "react";
import { createPortal } from "react-dom";
import { Check, ChevronDown, Loader2, Search, X, type LucideIcon } from "lucide-react";

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  kind?: "primary" | "soft" | "ghost" | "danger";
  icon?: LucideIcon;
  busy?: boolean;
};

export function Button({ kind = "soft", icon: Icon, busy, children, className = "", disabled, ...rest }: ButtonProps) {
  return (
    <button type="button" className={`btn btn-${kind} ${className}`} disabled={disabled || busy} {...rest}>
      {busy ? <Loader2 className="spin" size={16} /> : Icon && <Icon size={16} />}
      {children && <span>{children}</span>}
    </button>
  );
}

export function IconButton({
  icon: Icon, label, className = "", ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { icon: LucideIcon; label: string }) {
  return (
    <button type="button" className={`icon-btn ${className}`} aria-label={label} title={label} {...rest}>
      <Icon size={17} />
    </button>
  );
}

export function Field({ label, hint, children }: { label: string; hint?: ReactNode; children: ReactNode }) {
  return (
    <div className="field">
      <span className="field-label">{label}</span>
      {children}
      {hint && <span className="field-hint">{hint}</span>}
    </div>
  );
}

export function Input(props: InputHTMLAttributes<HTMLInputElement>) {
  return <input spellCheck={false} autoComplete="off" {...props} className={`input ${props.className ?? ""}`} />;
}

export function SearchInput({ value, onChange, placeholder, autoFocus }: {
  value: string; onChange(v: string): void; placeholder: string; autoFocus?: boolean;
}) {
  return (
    <div className="search">
      <Search size={16} aria-hidden />
      <Input
        type="text" value={value} placeholder={placeholder} aria-label={placeholder} autoFocus={autoFocus}
        onChange={(e) => onChange(e.target.value)}
      />
      {value && <IconButton icon={X} label="Borrar búsqueda" onClick={() => onChange("")} />}
    </div>
  );
}

export function Switch({ checked, onChange, label, hideLabel }: {
  checked: boolean; onChange(v: boolean): void; label: string; hideLabel?: boolean;
}) {
  return (
    <button
      type="button" role="switch" aria-checked={checked} aria-label={label} className="switch"
      onClick={() => onChange(!checked)}
    >
      <i aria-hidden />
      {!hideLabel && <span>{label}</span>}
    </button>
  );
}

export function Segmented<T extends string>({ value, options, onChange, label }: {
  value: T; options: { value: NoInfer<T>; label: string }[]; onChange(v: NoInfer<T>): void; label: string;
}) {
  return (
    <div className="segmented" role="group" aria-label={label}>
      {options.map((o) => (
        <button key={o.value} type="button" aria-pressed={o.value === value} onClick={() => onChange(o.value)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function Slider({ value, min, max, step = 1, onChange, onCommit, label }: {
  value: number; min: number; max: number; step?: number;
  onChange(v: number): void; onCommit?(): void; label: string;
}) {
  const pct = ((value - min) / (max - min)) * 100;
  return (
    <input
      type="range" className="slider" aria-label={label} min={min} max={max} step={step} value={value}
      style={{ "--pct": `${pct}%` } as React.CSSProperties}
      onChange={(e) => onChange(Number(e.target.value))} onPointerUp={onCommit} onKeyUp={onCommit}
    />
  );
}

/** Panel flotante anclado a un botón que se coloca donde haya sitio. */
export function Popover({ anchor, onClose, children, width, label }: {
  anchor: HTMLElement; onClose(): void; children: ReactNode; width?: number; label: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [style, setStyle] = useState<React.CSSProperties>({ visibility: "hidden" });
  useLayoutEffect(() => {
    const place = () => {
      const a = anchor.getBoundingClientRect();
      const w = Math.min(width ?? Math.max(a.width, 200), innerWidth - 24);
      const below = innerHeight - a.bottom - 20;
      const above = a.top - 20;
      const up = below < 320 && above > below;
      setStyle({
        width: w,
        left: Math.max(12, Math.min(a.left, innerWidth - w - 12)),
        maxHeight: Math.min(440, up ? above : below),
        ...(up ? { bottom: innerHeight - a.top + 8 } : { top: a.bottom + 8 }),
      });
    };
    place();
    addEventListener("resize", place);
    return () => removeEventListener("resize", place);
  }, [anchor, width]);
  useEffect(() => {
    const down = (e: PointerEvent) => {
      const t = e.target as Node;
      if (!ref.current?.contains(t) && !anchor.contains(t)) onClose();
    };
    const key = (e: globalThis.KeyboardEvent) => {
      if (e.key === "Escape") {
        e.stopPropagation();
        onClose();
        anchor.focus();
      }
    };
    document.addEventListener("pointerdown", down);
    document.addEventListener("keydown", key, true);
    return () => {
      document.removeEventListener("pointerdown", down);
      document.removeEventListener("keydown", key, true);
    };
  }, [anchor, onClose]);
  return createPortal(
    <div ref={ref} className="popover" role="dialog" aria-label={label} style={style}>{children}</div>,
    document.body,
  );
}

export interface Option<T extends string> { value: T; label: string; note?: string }

export function Select<T extends string>({ value, options, onChange, label, placeholder, disabled, className = "", children }: {
  value: T; options: Option<T>[]; onChange(v: NoInfer<T>): void; label: string; placeholder?: string;
  disabled?: boolean; className?: string; children?: ReactNode;
}) {
  const [anchor, setAnchor] = useState<HTMLElement | null>(null);
  const btn = useRef<HTMLButtonElement>(null);
  const current = options.find((o) => o.value === value);
  return (
    <>
      <button
        ref={btn} type="button" className={`select ${className}`} disabled={disabled}
        aria-haspopup="listbox" aria-expanded={!!anchor} aria-label={`${label}: ${current?.label ?? placeholder ?? ""}`}
        onClick={() => setAnchor(anchor ? null : btn.current)}
      >
        {children ?? <span className="select-value">{current?.label ?? placeholder}</span>}
        <ChevronDown size={16} aria-hidden />
      </button>
      {anchor && (
        <Popover anchor={anchor} onClose={() => setAnchor(null)} label={label}>
          <OptionList
            options={options} value={value} label={label}
            onPick={(v) => {
              setAnchor(null);
              btn.current?.focus();
              if (v !== value) onChange(v);
            }}
          />
        </Popover>
      )}
    </>
  );
}

function OptionList<T extends string>({ options, value, onPick, label }: {
  options: Option<T>[]; value: T; onPick(v: T): void; label: string;
}) {
  const [active, setActive] = useState(Math.max(0, options.findIndex((o) => o.value === value)));
  const list = useRef<HTMLDivElement>(null);
  const id = useId();
  useEffect(() => list.current?.focus({ preventScroll: true }), []);
  useEffect(() => {
    list.current?.children[active]?.scrollIntoView({ block: "nearest" });
  }, [active]);
  const key = (e: KeyboardEvent) => {
    const step = { ArrowDown: 1, ArrowUp: -1 }[e.key];
    if (step) setActive((a) => (a + step + options.length) % options.length);
    else if (e.key === "Home") setActive(0);
    else if (e.key === "End") setActive(options.length - 1);
    else if (e.key === "Enter" || e.key === " ") onPick(options[active].value);
    else return;
    e.preventDefault();
  };
  return (
    <div
      ref={list} className="options" role="listbox" aria-label={label} tabIndex={0}
      aria-activedescendant={`${id}-${active}`} onKeyDown={key}
    >
      {options.map((o, i) => (
        <div
          key={o.value} id={`${id}-${i}`} role="option" aria-selected={o.value === value}
          className={i === active ? "option active" : "option"}
          onPointerEnter={() => setActive(i)} onClick={() => onPick(o.value)}
        >
          <span>{o.label}</span>
          {o.note && <small>{o.note}</small>}
          {o.value === value && <Check size={15} aria-hidden />}
        </div>
      ))}
    </div>
  );
}

export function Modal({ title, onClose, children, actions }: {
  title: string; onClose(): void; children: ReactNode; actions: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const id = useId();
  useEffect(() => {
    const d = ref.current;
    if (d && !d.open) d.showModal();
  }, []);
  return createPortal(
    <dialog
      ref={ref} className="modal" aria-labelledby={id}
      onCancel={(e) => { e.preventDefault(); onClose(); }}
      onPointerDown={(e) => { if (e.target === ref.current) onClose(); }}
    >
      <div className="modal-body">
        <h2 id={id}>{title}</h2>
        {children}
        <div className="modal-actions">{actions}</div>
      </div>
    </dialog>,
    document.body,
  );
}

export function Confirm({ title, children, confirm, danger, onConfirm, onClose }: {
  title: string; children: ReactNode; confirm: string; danger?: boolean;
  onConfirm(): Promise<unknown> | void; onClose(): void;
}) {
  const [busy, setBusy] = useState(false);
  return (
    <Modal
      title={title} onClose={onClose}
      actions={
        <>
          <Button kind="ghost" onClick={onClose}>Cancelar</Button>
          <Button
            kind={danger ? "danger" : "primary"} busy={busy}
            onClick={async () => { setBusy(true); await onConfirm(); onClose(); }}
          >
            {confirm}
          </Button>
        </>
      }
    >
      {children}
    </Modal>
  );
}

export function Empty({ icon: Icon, title, children }: { icon: LucideIcon; title: string; children?: ReactNode }) {
  return (
    <div className="empty">
      <Icon size={28} strokeWidth={1.5} aria-hidden />
      <strong>{title}</strong>
      {children}
    </div>
  );
}

export function Loading({ text }: { text: string }) {
  return <div className="empty" role="status"><Loader2 className="spin" size={24} /><span>{text}</span></div>;
}

/** Icono remoto con inicial de reserva si no carga. */
export function Thumb({ src, name, size = 48 }: { src?: string | null; name: string; size?: number }) {
  const [bad, setBad] = useState(false);
  useEffect(() => setBad(false), [src]);
  return (
    <span className="thumb" style={{ width: size, height: size, fontSize: size * 0.42 }} aria-hidden>
      {src && !bad ? <img src={src} alt="" loading="lazy" onError={() => setBad(true)} /> : name.trim().charAt(0).toUpperCase()}
    </span>
  );
}

export function PageHead({ title, children, note }: { title: string; children?: ReactNode; note?: ReactNode }) {
  return (
    <header className="page-head">
      <div>
        <h1>{title}</h1>
        {note && <p>{note}</p>}
      </div>
      {children && <div className="page-actions">{children}</div>}
    </header>
  );
}
