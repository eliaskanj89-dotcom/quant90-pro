import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { api, ApiError, label, money, when } from "../lib/api";
import { useSession } from "../lib/session";
import { Badge, Button, Field, Input, Notice, PageHeader, Panel, Switch } from "../ui";
import { EventCenter } from "./centre";
import { PicksView, TrackerView } from "./views";

export const Today = () => <><PageHeader title="Today" sub="Events, scores and finals for the selected day." /><EventCenter base="/app" /></>;
export const Picks = () => <><PageHeader title="Picks" sub="Published single-market research. Facts we observed are shown separately from model estimates." /><PicksView base="/app" kind="pick" /></>;
export const Parlays = () => <><PageHeader title="Parlays" sub="Combined-market research. A combined price multiplies the risk; see the notes on each entry." /><PicksView base="/app" kind="parlay" /></>;
export const Results = () => <><PageHeader title="Results" sub="Settled selections and the full performance record, losses included." /><TrackerView /><div className="mt-6"><PicksView base="/app" settledOnly /></div></>;

export function Account() {
  const { me, config, refresh, logout } = useSession();
  const [name, setName] = useState(me?.display_name ?? "");
  const [cur, setCur] = useState("");
  const [next, setNext] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const prefs = useMutation({ mutationFn: (b: object) => api("/api/auth/me", { method: "PATCH", json: b }), onSuccess: () => refresh() });
  const pw = useMutation({
    mutationFn: () => api("/api/auth/password", { method: "POST", json: { current_password: cur, new_password: next } }),
    onSuccess: () => { setMsg({ ok: true, text: "Password changed. Other sessions were signed out." }); setCur(""); setNext(""); refresh(); },
    onError: (e) => setMsg({ ok: false, text: e instanceof ApiError ? e.message : "Could not change password" }),
  });
  const checkout = useMutation({
    mutationFn: () => api<{ url: string }>("/api/billing/checkout", { method: "POST" }),
    onSuccess: (r) => { window.location.href = r.url; },
    onError: (e) => setMsg({ ok: false, text: e instanceof ApiError ? e.message : "Checkout unavailable" }),
  });
  if (!me) return null;
  const vip = config?.plans.find((p) => p.code === "vip");
  return (
    <div className="max-w-2xl space-y-4">
      <PageHeader title="Account" />
      <Panel title="Membership">
        <dl className="grid grid-cols-2 gap-y-2 text-sm">
          <dt className="text-muted">Email</dt><dd>{me.email}</dd>
          <dt className="text-muted">Plan</dt><dd><Badge tone={me.vip_access ? "accent" : "neutral"}>{me.vip_access ? "VIP" : "Free"}</Badge></dd>
          <dt className="text-muted">Status</dt><dd>{label(me.subscription_status)}</dd>
          <dt className="text-muted">Current period ends</dt><dd>{when(me.current_period_end)}</dd>
        </dl>
        {!me.vip_access && (
          <div className="mt-4 border-t border-line pt-4">
            {config?.payments_enabled && config.paid_content_enabled
              ? <Button variant="primary" onClick={() => checkout.mutate()} disabled={checkout.isPending}>Upgrade to VIP{vip ? ` – ${money(vip.price_cents, vip.currency)}/month` : ""}</Button>
              : <Notice title="VIP is not open yet">Paid membership has not been launched. It needs payment and legal review first, so no payment can be taken today.</Notice>}
          </div>
        )}
        {msg && !pw.isPending && <p className={`mt-3 text-sm ${msg.ok ? "text-pos" : "text-neg"}`} role="status">{msg.text}</p>}
      </Panel>
      <Panel title="Preferences">
        <div className="space-y-3">
          <Field label="Display name"><Input value={name} maxLength={80} onChange={(e) => setName(e.target.value)} onBlur={() => name !== (me.display_name ?? "") && prefs.mutate({ display_name: name })} /></Field>
          <Switch label="Email me when new research is published (VIP)" checked={me.notify_new_research} onChange={(v) => prefs.mutate({ notify_new_research: v })} />
          <p className="text-xs text-muted">No email sender is connected yet, so notifications are queued and not delivered.</p>
        </div>
      </Panel>
      <Panel title="Change password">
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); setMsg(null); pw.mutate(); }}>
          <Field label="Current password"><Input type="password" autoComplete="current-password" value={cur} onChange={(e) => setCur(e.target.value)} required /></Field>
          <Field label="New password" hint="At least 10 characters."><Input type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} required minLength={10} /></Field>
          <Button type="submit" disabled={pw.isPending}>Change password</Button>
        </form>
      </Panel>
      <Panel title="Responsible gambling">
        <p className="text-sm text-muted">{config?.helpline}</p>
      </Panel>
      <Button variant="ghost" onClick={() => logout()}>Log out</Button>
    </div>
  );
}

