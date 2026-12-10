import * as RSelect from "@radix-ui/react-select";
import * as RSwitch from "@radix-ui/react-switch";
import * as RTabs from "@radix-ui/react-tabs";
import * as RDialog from "@radix-ui/react-dialog";
import { Check, ChevronDown, Info, Lock, TriangleAlert, X } from "lucide-react";
import { Link } from "react-router-dom";
import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, SelectHTMLAttributes, TextareaHTMLAttributes } from "react";

export const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");

const btn = "inline-flex items-center justify-center gap-2 rounded-md px-3.5 h-9 text-sm font-medium transition-colors disabled:opacity-50 disabled:pointer-events-none whitespace-nowrap";
const variants = {
  primary: "bg-accent text-accent-ink hover:brightness-110",
  secondary: "border border-line bg-surface text-ink hover:bg-raised",
  ghost: "text-muted hover:text-ink hover:bg-raised",
  danger: "border border-neg/40 text-neg hover:bg-neg/10",
};
type V = keyof typeof variants;

export function Button({ variant = "secondary", className, ...p }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: V }) {
  return <button {...p} className={cx(btn, variants[variant], className)} />;
}
export function LinkButton({ to, variant = "secondary", className, children }: { to: string; variant?: V; className?: string; children: ReactNode }) {
  return <Link to={to} className={cx(btn, variants[variant], className)}>{children}</Link>;
}

export function Badge({ tone = "neutral", children }: { tone?: "neutral" | "accent" | "pos" | "neg" | "warn"; children: ReactNode }) {
  const t = { neutral: "bg-raised text-muted", accent: "bg-accent/15 text-accent", pos: "bg-pos/15 text-pos", neg: "bg-neg/15 text-neg", warn: "bg-warn/15 text-warn" }[tone];
  return <span className={cx("inline-flex items-center rounded-sm px-1.5 py-0.5 text-xs font-medium", t)}>{children}</span>;
}

export function Notice({ tone = "info", title, children }: { tone?: "info" | "warn" | "neg"; title?: string; children: ReactNode }) {
  const Icon = tone === "info" ? Info : TriangleAlert;
  const c = { info: "border-accent/40 bg-accent/5", warn: "border-warn/50 bg-warn/10", neg: "border-neg/50 bg-neg/10" }[tone];
  return (
    <div role={tone === "info" ? "note" : "alert"} className={cx("flex gap-3 rounded-md border px-3.5 py-3 text-sm", c)}>
      <Icon className="mt-0.5 h-4 w-4 shrink-0 text-muted" aria-hidden />
      <div>{title && <p className="font-medium">{title}</p>}<div className="text-muted">{children}</div></div>
    </div>
  );
}

export function PageHeader({ title, sub, actions }: { title: string; sub?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div><h1 className="text-2xl font-semibold tracking-tight">{title}</h1>{sub && <p className="mt-1 max-w-2xl text-sm text-muted">{sub}</p>}</div>
      {actions}
    </div>
  );
}

export function Panel({ title, right, children, className }: { title?: string; right?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={cx("rounded-md border border-line bg-surface", className)}>
      {(title || right) && <header className="flex items-center justify-between gap-3 border-b border-line px-4 py-2.5"><h2 className="text-sm font-semibold">{title}</h2>{right}</header>}
      <div className="p-4">{children}</div>
    </section>
  );
}

export function Stat({ label, value, hint, tone }: { label: string; value: ReactNode; hint?: ReactNode; tone?: "pos" | "neg" }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs uppercase tracking-wide text-muted">{label}</dt>
      <dd className={cx("num mt-1 text-xl font-semibold", tone === "pos" && "text-pos", tone === "neg" && "text-neg")}>{value}</dd>
      {hint && <p className="mt-0.5 text-xs text-muted">{hint}</p>}
    </div>
  );
}

const field = "h-9 w-full rounded-md border border-line bg-surface px-3 text-sm placeholder:text-muted/70 focus:border-accent";
export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return <label className="block text-sm"><span className="mb-1 block font-medium">{label}</span>{children}{hint && <span className="mt-1 block text-xs text-muted">{hint}</span>}</label>;
}
export const Input = (p: InputHTMLAttributes<HTMLInputElement>) => <input {...p} className={cx(field, p.className)} />;
export const Textarea = (p: TextareaHTMLAttributes<HTMLTextAreaElement>) => <textarea {...p} className={cx(field, "h-auto min-h-24 py-2", p.className)} />;
export const NativeSelect = (p: SelectHTMLAttributes<HTMLSelectElement>) => <select {...p} className={cx(field, p.className)} />;

export function Select({ value, onChange, options, placeholder, label }: { value: string; onChange: (v: string) => void; options: { value: string; label: string }[]; placeholder: string; label: string }) {
  const ALL = "__all";
  return (
    <RSelect.Root value={value || ALL} onValueChange={(v) => onChange(v === ALL ? "" : v)}>
      <RSelect.Trigger aria-label={label} className="inline-flex h-9 min-w-36 items-center justify-between gap-2 rounded-md border border-line bg-surface px-3 text-sm hover:bg-raised">
        <RSelect.Value placeholder={placeholder} /><RSelect.Icon><ChevronDown className="h-4 w-4 text-muted" /></RSelect.Icon>
      </RSelect.Trigger>
      <RSelect.Portal>
        <RSelect.Content position="popper" sideOffset={4} className="z-50 max-h-72 min-w-[var(--radix-select-trigger-width)] overflow-auto rounded-md border border-line bg-surface p-1 shadow-lg">
          <RSelect.Viewport>
            {[{ value: ALL, label: placeholder }, ...options].map((o) => (
              <RSelect.Item key={o.value} value={o.value} className="relative flex h-8 cursor-pointer select-none items-center rounded-sm pl-7 pr-3 text-sm outline-none data-[highlighted]:bg-raised">
                <RSelect.ItemIndicator className="absolute left-2"><Check className="h-3.5 w-3.5" /></RSelect.ItemIndicator>
                <RSelect.ItemText>{o.label}</RSelect.ItemText>
              </RSelect.Item>
            ))}
          </RSelect.Viewport>
        </RSelect.Content>
      </RSelect.Portal>
    </RSelect.Root>
  );
}

export function Switch({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <label className="flex items-center justify-between gap-4 text-sm">
      <span>{label}</span>
      <RSwitch.Root checked={checked} onCheckedChange={onChange} className="relative h-5 w-9 rounded-full bg-line data-[state=checked]:bg-accent transition-colors">
        <RSwitch.Thumb className="block h-4 w-4 translate-x-0.5 rounded-full bg-white transition-transform data-[state=checked]:translate-x-[18px]" />
      </RSwitch.Root>
    </label>
  );
}

export function Tabs({ tabs, value, onChange }: { tabs: { value: string; label: string }[]; value: string; onChange: (v: string) => void }) {
  return (
    <RTabs.Root value={value} onValueChange={onChange}>
      <RTabs.List className="flex gap-1 overflow-x-auto border-b border-line" aria-label="Sections">
        {tabs.map((t) => (
          <RTabs.Trigger key={t.value} value={t.value} className="-mb-px h-9 whitespace-nowrap border-b-2 border-transparent px-3 text-sm text-muted hover:text-ink data-[state=active]:border-accent data-[state=active]:text-ink">{t.label}</RTabs.Trigger>
        ))}
      </RTabs.List>
    </RTabs.Root>
  );
}

export function Dialog({ open, onOpenChange, title, children }: { open: boolean; onOpenChange: (o: boolean) => void; title: string; children: ReactNode }) {
  return (
    <RDialog.Root open={open} onOpenChange={onOpenChange}>
      <RDialog.Portal>
        <RDialog.Overlay className="fixed inset-0 z-40 bg-black/50" />
        <RDialog.Content className="fixed left-1/2 top-1/2 z-50 max-h-[90vh] w-[min(92vw,640px)] -translate-x-1/2 -translate-y-1/2 overflow-auto rounded-md border border-line bg-surface p-5 shadow-xl">
          <div className="mb-4 flex items-center justify-between"><RDialog.Title className="text-lg font-semibold">{title}</RDialog.Title>
            <RDialog.Close aria-label="Close" className="rounded-sm p-1 text-muted hover:bg-raised"><X className="h-4 w-4" /></RDialog.Close></div>
          <RDialog.Description className="sr-only">{title}</RDialog.Description>
          {children}
        </RDialog.Content>
      </RDialog.Portal>
    </RDialog.Root>
  );
}

export const Locked = ({ what = "VIP" }: { what?: string }) => <span className="inline-flex items-center gap-1 text-xs text-muted"><Lock className="h-3.5 w-3.5" aria-hidden />{what}</span>;
export const Loading = ({ rows = 4 }: { rows?: number }) => <div aria-busy="true" className="space-y-2">{Array.from({ length: rows }).map((_, i) => <div key={i} className="h-8 animate-pulse rounded-sm bg-raised" />)}</div>;
export const ErrorNote = ({ error }: { error: unknown }) => <Notice tone="neg" title="Could not load">{error instanceof Error ? error.message : "Unknown error"}</Notice>;
export const Empty = ({ children }: { children: ReactNode }) => <p className="rounded-md border border-dashed border-line px-4 py-8 text-center text-sm text-muted">{children}</p>;
