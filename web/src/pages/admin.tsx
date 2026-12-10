import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, ApiError, label, money, pct, qs, units, when } from "../lib/api";
import type { PickDetail, SportEvent, Tracker } from "../lib/api";
import { Badge, Button, Dialog, Empty, ErrorNote, Field, Input, Loading, NativeSelect, Notice, PageHeader, Panel, Stat, Switch, Textarea } from "../ui";
import { createColumnHelper, DataTable, features } from "../ui/DataTable";
import type { Col, RowData } from "../ui/DataTable";
import { OutcomeBadge, StatusBadge, TrackerView } from "./views";

const A = (p: string) => `/api/admin${p}`;
const errText = (e: unknown) => (e instanceof ApiError ? e.message : e instanceof Error ? e.message : "Failed");
function col<T extends RowData>(build: (h: ReturnType<typeof createColumnHelper<typeof features, T>>) => unknown): Col<T>[] {
  return build(createColumnHelper<typeof features, T>()) as Col<T>[];
}
const Json = ({ v }: { v: unknown }) => <pre className="max-h-96 overflow-auto rounded-md border border-line bg-raised p-3 text-xs">{JSON.stringify(v, null, 2)}</pre>;

// ---------------------------------------------------------------- overview
type Metrics = { users: number; signups_last_30_days: number; active_vip: number; vip_by_provider: Record<string, number>; recurring_revenue_cents: number; revenue_note: string; published_picks: number; entries_by_status: Record<string, number>; notification_outbox_pending: number; tracker: { settled: number; units_profit: number; roi: number | null } };
export function Overview() {
  const m = useQuery({ queryKey: ["a-metrics"], queryFn: () => api<Metrics>(A("/metrics")) });
  const cfg = useQuery({ queryKey: ["a-settings"], queryFn: () => api<Record<string, unknown>>(A("/settings")) });
  if (m.isLoading) return <Loading />;
  if (m.error) return <ErrorNote error={m.error} />;
  const d = m.data!;
  return (
    <div className="space-y-4">
      <PageHeader title="Overview" sub="Business and publication metrics. Revenue counts Stripe subscriptions only." />
      {cfg.data && !cfg.data.payments_enabled && <Notice tone="warn" title="Payments are not activated">No payment can be taken. Paid content stays {cfg.data.paid_content_enabled ? "enabled" : "disabled"}. Activation needs legal review and your approval (see docs/12).</Notice>}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Registered users" value={d.users} hint={`${d.signups_last_30_days} in last 30 days`} />
        <Stat label="Active VIP" value={d.active_vip} hint={Object.entries(d.vip_by_provider).map(([k, v]) => `${k}: ${v}`).join(", ") || "none"} />
        <Stat label="Recurring revenue" value={money(d.recurring_revenue_cents)} hint="Stripe only" />
        <Stat label="Published selections" value={d.published_picks} hint={`${d.tracker.settled} settled`} />
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        <Panel title="Publication pipeline">
          <ul className="space-y-1 text-sm">{["draft", "in_review", "approved", "scheduled", "published", "rejected"].map((s) => <li key={s} className="flex justify-between"><span>{label(s)}</span><span className="num">{d.entries_by_status[s] ?? 0}</span></li>)}</ul>
          <p className="mt-3 text-xs text-muted">Queued notifications with no sender connected: {d.notification_outbox_pending}</p>
        </Panel>
        <Panel title="Record summary (includes demo entries)"><p className="text-sm">Settled: <span className="num">{d.tracker.settled}</span> · Hypothetical units: <span className="num">{units(d.tracker.units_profit)}</span> · ROI: <span className="num">{pct(d.tracker.roi)}</span></p><p className="mt-2 text-xs text-muted">{d.revenue_note}</p></Panel>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- events
export function Events() {
  const [days, setDays] = useState("7");
  const [sport, setSport] = useState("");
  const [sel, setSel] = useState<string | null>(null);
  const q = useQuery({ queryKey: ["a-events", days, sport], queryFn: () => api<{ events: (SportEvent & { source: string })[] }>(A(`/events${qs({ days, sport })}`)) });
  const detail = useQuery({ queryKey: ["a-event", sel], enabled: !!sel, queryFn: () => api<unknown>(A(`/events/${sel}`)) });
  const cols = col<SportEvent>((h) => h.columns([
    h.accessor("date", { header: "Date" }), h.accessor("sport", { header: "Sport" }), h.accessor("competition", { header: "Competition" }),
    h.accessor((r) => (r.home && r.away ? `${r.home} v ${r.away}` : r.name ?? ""), { id: "ev", header: "Event" }),
    h.accessor("status", { header: "Status", cell: (i) => <StatusBadge s={i.getValue()} /> }), h.accessor("source", { header: "Source" }),
  ]));
  return (
    <div>
      <PageHeader title="Events" sub="Upcoming and recent events from the collected data. Select a row to inspect stored data." />
      <div className="mb-3 flex gap-2"><NativeSelect aria-label="Window" value={days} onChange={(e) => setDays(e.target.value)} className="!w-36"><option value="3">Next 3 days</option><option value="7">Next 7 days</option><option value="30">Next 30 days</option></NativeSelect><Input aria-label="Sport" placeholder="Sport (e.g. nfl)" value={sport} onChange={(e) => setSport(e.target.value)} className="!w-44" /></div>
      {q.isLoading ? <Loading /> : q.error ? <ErrorNote error={q.error} /> : <DataTable data={q.data!.events} columns={cols} onRow={(e) => setSel(e.id)} empty="No events in this window. The collector may not have synced yet." />}
      <Dialog open={!!sel} onOpenChange={(o) => !o && setSel(null)} title="Stored event data">{detail.isLoading ? <Loading /> : detail.error ? <ErrorNote error={detail.error} /> : <Json v={detail.data} />}</Dialog>
    </div>
  );
}

// ---------------------------------------------------------------- data and providers
type Prov = { source: string; name: string; state: string; last_success: string | null; consecutive_failures: number; last_error: string | null; expected_refresh: string };
export function Data() {
  const q = useQuery({ queryKey: ["a-prov"], queryFn: () => api<{ providers: Prov[]; issue_counts: Record<string, number>; open_issues: { checked_at: string; kind: string; entity: string; entity_id: string; detail: unknown }[] }>(A("/providers")) });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorNote error={q.error} />;
  const tone = (s: string) => (s.startsWith("fresh") ? "pos" : s.startsWith("stale") || s.startsWith("failing") ? "neg" : s.includes("frozen") || s.includes("not_configured") || s.includes("never") ? "warn" : "neutral") as "pos" | "neg" | "warn" | "neutral";
  const cols = col<Prov>((h) => h.columns([
    h.accessor("name", { header: "Provider" }), h.accessor("state", { header: "State", cell: (i) => <Badge tone={tone(i.getValue())}>{label(i.getValue())}</Badge> }),
    h.accessor("last_success", { header: "Last success", cell: (i) => <span className="num text-muted">{when(i.getValue())}</span> }),
    h.accessor("expected_refresh", { header: "Expected refresh" }), h.accessor("consecutive_failures", { header: "Failures" }),
    h.accessor((r) => r.last_error ?? "", { id: "err", header: "Last error", cell: (i) => <span className="text-xs text-muted">{i.getValue()}</span> }),
  ]));
  return (
    <div className="space-y-4">
      <PageHeader title="Data and providers" sub="Freshness of every source. A frozen dataset is historical only and is never shown as live." />
      <DataTable data={q.data!.providers} columns={cols} />
      <Panel title={`Open data-quality issues (${q.data!.open_issues.length})`}>{q.data!.open_issues.length ? <Json v={q.data!.open_issues.slice(0, 25)} /> : <p className="text-sm text-muted">No open reconciliation issues.</p>}</Panel>
    </div>
  );
}

// ---------------------------------------------------------------- statistical research
export function Research() {
  const models = useQuery({ queryKey: ["a-models"], queryFn: () => api<{ models: Record<string, string> }>(A("/models")) });
  const [name, setName] = useState("");
  const run = useMutation({ mutationFn: (n: string) => api<unknown>(A(`/models/${n}/run`), { method: "POST" }) });
  return (
    <div className="space-y-4">
      <PageHeader title="Statistical research" sub="Run the research models over stored history. Results are estimates with bootstrap intervals, not recommendations." />
      <Notice title="Read this first">In our own tests the closing market price beat our models, so a model disagreeing with the market is not evidence of an edge.</Notice>
      <div className="flex flex-wrap items-end gap-2">
        <Field label="Model"><NativeSelect value={name} onChange={(e) => setName(e.target.value)} className="!w-96 max-w-full"><option value="">Select…</option>{Object.entries(models.data?.models ?? {}).map(([k, v]) => <option key={k} value={k}>{k} – {v}</option>)}</NativeSelect></Field>
        <Button variant="primary" disabled={!name || run.isPending} onClick={() => run.mutate(name)}>{run.isPending ? "Running…" : "Run"}</Button>
      </div>
      {run.error && <ErrorNote error={run.error} />}
      {run.data != null && <Json v={run.data} />}
    </div>
  );
}

// ---------------------------------------------------------------- research entries
type Entry = { id: string; kind: string; title: string; status: string; tier: string; sport: string; competition: string; event_name: string; market: string | null; selection: string | null; line: number | null; observed_odds: number | null; odds_source: string | null; odds_captured_at: string | null; model_name: string | null; model_prob: number | null; prob_low: number | null; prob_high: number | null; rationale: string; sources: string[] | null; legs: unknown[] | null; scheduled_for: string | null; validation_note: string | null; event_id: string | null; start_time: string | null; is_demo: boolean; problems: string[]; reject_reason?: string | null };
const blank = { kind: "pick", title: "", event_id: "", sport: "", competition: "", event_name: "", start_time: "", market: "h2h", selection: "", line: "", units: "1", observed_odds: "", odds_source: "", odds_captured_at: "", model_name: "", model_prob: "", prob_low: "", prob_high: "", rationale: "", sources: "", legs: "", tier: "vip", validation_note: "" };
type Form = typeof blank;
const num = (s: string) => (s.trim() === "" ? null : Number(s));
const iso = (s: string) => (s ? new Date(s).toISOString() : null);

export function Entries() {
  const qc = useQueryClient();
  const [status, setStatus] = useState("");
  const [edit, setEdit] = useState<{ id: string | null; f: Form } | null>(null);
  const [sched, setSched] = useState<{ id: string; when: string } | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const q = useQuery({ queryKey: ["a-entries", status], queryFn: () => api<{ entries: Entry[] }>(A(`/entries${qs({ status })}`)) });
  const refresh = () => { qc.invalidateQueries({ queryKey: ["a-entries"] }); qc.invalidateQueries({ queryKey: ["a-metrics"] }); };
  const act = useMutation({
    mutationFn: ({ id, action, body }: { id: string; action: string; body?: object }) => api(A(`/entries/${id}/${action}`), { method: "POST", json: body ?? {} }),
    onSuccess: () => { setMsg(null); setSched(null); refresh(); }, onError: (e) => setMsg(errText(e)),
  });
  const save = useMutation({
    mutationFn: ({ id, f }: { id: string | null; f: Form }) => {
      const body = { ...f, event_id: f.event_id || null, start_time: f.start_time || null, selection: f.selection || null, line: num(f.line), units: num(f.units) ?? 1, observed_odds: num(f.observed_odds), odds_source: f.odds_source || null, odds_captured_at: iso(f.odds_captured_at), model_name: f.model_name || null, model_prob: num(f.model_prob), prob_low: num(f.prob_low), prob_high: num(f.prob_high), sources: f.sources.split("\n").map((s) => s.trim()).filter(Boolean), legs: f.legs.trim() ? JSON.parse(f.legs) : null, validation_note: f.validation_note || null, market: f.kind === "parlay" ? "parlay" : f.market || null };
      return api(A(id ? `/entries/${id}` : "/entries"), { method: id ? "PUT" : "POST", json: body });
    },
    onSuccess: () => { setEdit(null); setMsg(null); refresh(); }, onError: (e) => setMsg(errText(e)),
  });
  const toForm = (e: Entry): Form => ({ ...blank, kind: e.kind, title: e.title, event_id: e.event_id ?? "", sport: e.sport, competition: e.competition, event_name: e.event_name, start_time: e.start_time ?? "", market: e.market ?? "h2h", selection: e.selection ?? "", line: e.line?.toString() ?? "", units: (e as Entry & { units?: number }).units?.toString() ?? "1", observed_odds: e.observed_odds?.toString() ?? "", odds_source: e.odds_source ?? "", odds_captured_at: e.odds_captured_at?.slice(0, 16) ?? "", model_name: e.model_name ?? "", model_prob: e.model_prob?.toString() ?? "", prob_low: e.prob_low?.toString() ?? "", prob_high: e.prob_high?.toString() ?? "", rationale: e.rationale, sources: (e.sources ?? []).join("\n"), legs: e.legs ? JSON.stringify(e.legs, null, 1) : "", tier: e.tier, validation_note: e.validation_note ?? "" });
  const set = (k: keyof Form) => (ev: { target: { value: string } }) => setEdit((s) => s && { ...s, f: { ...s.f, [k]: ev.target.value } });
  const tone = (s: string) => (s === "published" ? "pos" : s === "rejected" ? "neg" : s === "draft" ? "neutral" : "warn") as "pos" | "neg" | "warn" | "neutral";
  const next: Record<string, [string, string][]> = { draft: [["research_pending", "Mark research pending"], ["data_incomplete", "Mark data incomplete"], ["submit", "Submit for review"]], research_pending: [["data_incomplete", "Mark data incomplete"], ["submit", "Submit for review"]], data_incomplete: [["research_pending", "Mark research pending"], ["submit", "Submit for review"]], in_review: [["approve", "Approve"], ["reject", "Reject"]], approved: [["schedule", "Schedule"], ["publish", "Publish now"]], scheduled: [["publish", "Publish now"]], rejected: [["submit", "Resubmit"]] };
  return (
    <div className="space-y-4">
      <PageHeader title="Research entries" sub="Nothing is published without approval. Compliance checks run before every approval and publication." actions={<Button variant="primary" onClick={() => setEdit({ id: null, f: blank })}>New entry</Button>} />
      <NativeSelect aria-label="Status" value={status} onChange={(e) => setStatus(e.target.value)} className="!w-48"><option value="">All statuses</option>{["draft", "in_review", "approved", "scheduled", "published", "rejected"].map((s) => <option key={s} value={s}>{label(s)}</option>)}</NativeSelect>
      {msg && !edit && <Notice tone="neg" title="Action blocked">{msg}</Notice>}
      {q.isLoading ? <Loading /> : q.error ? <ErrorNote error={q.error} /> : q.data!.entries.length === 0 ? <Empty>No entries.</Empty> : (
        <ul className="space-y-2">
          {q.data!.entries.map((e) => (
            <li key={e.id} className="rounded-md border border-line bg-surface p-3">
              <div className="flex flex-wrap items-center gap-2"><Badge tone={tone(e.status)}>{label((e as Entry & { lifecycle?: string }).lifecycle ?? e.status)}</Badge><Badge tone={e.tier === "vip" ? "accent" : "neutral"}>{e.tier === "vip" ? "VIP" : "Free"}</Badge><Badge>{label(e.kind)}</Badge>{e.is_demo && <Badge tone="warn">Demo</Badge>}<span className="font-medium">{e.title}</span></div>
              <p className="mt-1 text-sm text-muted">{e.sport} · {e.competition} · {e.event_name}{e.scheduled_for && <> · scheduled {when(e.scheduled_for)}</>}</p>
              {((e as Entry & { rights?: { source: string; status: string }[] }).rights ?? []).length > 0 && <p className="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-muted">Data rights: {((e as Entry & { rights?: { source: string; status: string }[] }).rights ?? []).map((r) => <Badge key={r.source} tone={r.status.startsWith("permitted") ? "pos" : "neg"}>{r.source}: {r.status.replace("_", " ")}</Badge>)}</p>}
              {e.problems.length > 0 && e.status !== "published" && <ul className="mt-2 list-disc pl-5 text-xs text-warn">{e.problems.map((p) => <li key={p}>{p}</li>)}</ul>}
              <div className="mt-2 flex flex-wrap gap-2">
                {e.status !== "published" && <Button onClick={() => setEdit({ id: e.id, f: toForm(e) })}>Edit</Button>}
                {(next[e.status] ?? []).map(([a, t]) => <Button key={a} variant={a === "approve" || a === "publish" ? "primary" : "secondary"} disabled={act.isPending}
                  onClick={() => { if (a === "schedule") setSched({ id: e.id, when: "" }); else if (a === "reject") { const r = window.prompt("Reason for rejection"); if (r) act.mutate({ id: e.id, action: a, body: { reason: r } }); } else act.mutate({ id: e.id, action: a }); }}>{t}</Button>)}
              </div>
            </li>
          ))}
        </ul>
      )}
      <Dialog open={!!sched} onOpenChange={(o) => !o && setSched(null)} title="Schedule publication">
        <Field label="Publish at (your local time)"><Input type="datetime-local" value={sched?.when ?? ""} onChange={(e) => setSched((s) => s && { ...s, when: e.target.value })} /></Field>
        {msg && <p className="mt-2 text-sm text-neg">{msg}</p>}
        <div className="mt-4 flex justify-end"><Button variant="primary" disabled={!sched?.when} onClick={() => sched && act.mutate({ id: sched.id, action: "schedule", body: { when: new Date(sched.when).toISOString() } })}>Schedule</Button></div>
      </Dialog>
      <Dialog open={!!edit} onOpenChange={(o) => !o && setEdit(null)} title={edit?.id ? "Edit entry" : "New entry"}>
        {edit && (
          <form className="max-h-[70vh] space-y-3 overflow-y-auto pr-1" onSubmit={(ev) => { ev.preventDefault(); try { save.mutate(edit); } catch (x) { setMsg(errText(x)); } }}>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Kind"><NativeSelect value={edit.f.kind} onChange={set("kind")}><option value="pick">Pick</option><option value="parlay">Parlay</option><option value="research">Research note</option></NativeSelect></Field>
              <Field label="Access"><NativeSelect value={edit.f.tier} onChange={set("tier")}><option value="vip">VIP</option><option value="free">Free</option></NativeSelect></Field>
            </div>
            <Field label="Title"><Input value={edit.f.title} onChange={set("title")} required minLength={3} /></Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Sport"><Input value={edit.f.sport} onChange={set("sport")} required /></Field>
              <Field label="Competition"><Input value={edit.f.competition} onChange={set("competition")} required /></Field>
            </div>
            <Field label="Event name"><Input value={edit.f.event_name} onChange={set("event_name")} required /></Field>
            <Field label="Linked event id" hint="Required for automatic settlement."><Input value={edit.f.event_id} onChange={set("event_id")} /></Field>
            {edit.f.kind !== "parlay" && <div className="grid grid-cols-3 gap-3">
              <Field label="Market"><NativeSelect value={edit.f.market} onChange={set("market")}><option value="h2h">h2h</option><option value="total">total</option><option value="spread">spread</option></NativeSelect></Field>
              <Field label="Selection"><Input value={edit.f.selection} onChange={set("selection")} /></Field>
              <Field label="Line"><Input inputMode="decimal" value={edit.f.line} onChange={set("line")} /></Field>
            </div>}
            {edit.f.kind === "parlay" && <Field label="Legs (JSON)" hint='[{"event_id":"…","event_name":"…","market":"h2h","selection":"home","odds":1.9}, …] – at least two different events.'><Textarea value={edit.f.legs} onChange={set("legs")} /></Field>}
            <div className="grid grid-cols-4 gap-3">
              <Field label="Hypothetical units"><Input inputMode="decimal" value={edit.f.units} onChange={set("units")} /></Field>
              <Field label="Observed odds (decimal)"><Input inputMode="decimal" value={edit.f.observed_odds} onChange={set("observed_odds")} /></Field>
              <Field label="Odds source"><Input value={edit.f.odds_source} onChange={set("odds_source")} /></Field>
              <Field label="Captured at"><Input type="datetime-local" value={edit.f.odds_captured_at} onChange={set("odds_captured_at")} /></Field>
            </div>
            <div className="grid grid-cols-4 gap-3">
              <Field label="Model"><Input value={edit.f.model_name} onChange={set("model_name")} /></Field>
              <Field label="Probability"><Input inputMode="decimal" value={edit.f.model_prob} onChange={set("model_prob")} /></Field>
              <Field label="Interval low"><Input inputMode="decimal" value={edit.f.prob_low} onChange={set("prob_low")} /></Field>
              <Field label="Interval high"><Input inputMode="decimal" value={edit.f.prob_high} onChange={set("prob_high")} /></Field>
            </div>
            <Field label="Validation note" hint="Required with a model probability: which out-of-sample test supports it."><Textarea value={edit.f.validation_note} onChange={set("validation_note")} /></Field>
            <Field label="Rationale"><Textarea value={edit.f.rationale} onChange={set("rationale")} /></Field>
            <Field label="Sources (one per line)"><Textarea value={edit.f.sources} onChange={set("sources")} /></Field>
            {msg && <p className="text-sm text-neg" role="alert">{msg}</p>}
            <div className="flex justify-end gap-2"><Button type="button" onClick={() => setEdit(null)}>Cancel</Button><Button type="submit" variant="primary" disabled={save.isPending}>Save draft</Button></div>
          </form>
        )}
      </Dialog>
    </div>
  );
}

// ---------------------------------------------------------------- published record
export function Record() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["a-picks"], queryFn: () => api<{ picks: PickDetail[]; tracker: Tracker }>(A("/picks")) });
  const chain = useQuery({ queryKey: ["a-chain"], queryFn: () => api<{ intact: boolean; records: number; first_bad_seq: number | null }>(A("/chain")) });
  const [fix, setFix] = useState<{ id: string; outcome: string; reason: string } | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const settle = useMutation({ mutationFn: () => api<{ settled: number }>(A("/settle"), { method: "POST" }), onSuccess: () => qc.invalidateQueries({ queryKey: ["a-picks"] }) });
  const correct = useMutation({ mutationFn: (f: NonNullable<typeof fix>) => api(A(`/picks/${f.id}/correct`), { method: "POST", json: { outcome: f.outcome, reason: f.reason } }), onSuccess: () => { setFix(null); setMsg(null); qc.invalidateQueries({ queryKey: ["a-picks"] }); qc.invalidateQueries({ queryKey: ["a-review"] }); qc.invalidateQueries({ queryKey: ["a-disputes"] }); }, onError: (e) => setMsg(errText(e)) });
  const dq = useQuery({ queryKey: ["a-disputes"], queryFn: () => api<{ disputes: { pick_id: string; seq: number; event_name: string; ledger_outcome: string; reason: string }[] }>(A("/disputes")) });
  const rq = useQuery({ queryKey: ["a-review"], queryFn: () => api<{ queue: { pick_id: string; seq: number; event_name: string; reasons: string[] }[] }>(A("/review-queue")) });
  const cols = col<PickDetail>((h) => h.columns([
    h.accessor("seq", { header: "#" }), h.accessor("published_at", { header: "Published", cell: (i) => <span className="num text-muted">{when(i.getValue())}</span> }),
    h.accessor("title", { header: "Selection" }), h.accessor("tier", { header: "Access" }),
    h.accessor((r) => r.settlement?.outcome ?? "", { id: "o", header: "Outcome", cell: (i) => <><OutcomeBadge o={i.row.original.settlement?.outcome} />{i.row.original.settlement?.corrected && <Badge tone="warn">Corrected</Badge>}</> }),
    h.display({ id: "fix", header: "", cell: (i) => <Button variant="ghost" onClick={(ev) => { ev.stopPropagation(); setFix({ id: i.row.original.id, outcome: "void", reason: "" }); }}>{i.row.original.settlement?.outcome === "pending" ? "Settle manually" : "Correct"}</Button> }),
  ]));
  return (
    <div className="space-y-4">
      <PageHeader title="Published record" sub="Append-only. Settled records cannot be edited or deleted; a correction adds a new row with a reason and an audit entry." actions={<Button onClick={() => settle.mutate()} disabled={settle.isPending}>Run settlement</Button>} />
      {chain.data && <Notice tone={chain.data.intact ? "info" : "neg"} title={chain.data.intact ? "Hash chain intact" : "Hash chain BROKEN"}>{chain.data.records} records verified{chain.data.first_bad_seq != null && <> · first bad record #{chain.data.first_bad_seq}</>}.</Notice>}
      {settle.data && <p className="text-sm text-muted" role="status">Settled {settle.data.settled} selection(s).</p>}
      {dq.data && dq.data.disputes.length > 0 && <Notice tone="neg" title={`${dq.data.disputes.length} disputed settlement(s): the source result changed after settlement`}><ul className="mt-1 list-disc pl-4">{dq.data.disputes.map((r) => <li key={r.pick_id}>#{r.seq} {r.event_name} (ledger: {label(r.ledger_outcome)}): {r.reason}. <button className="text-accent underline" onClick={() => setFix({ id: r.pick_id, outcome: r.ledger_outcome, reason: "" })}>Append correction</button></li>)}</ul></Notice>}
      {rq.data && rq.data.queue.length > 0 && <Notice tone="warn" title={`${rq.data.queue.length} selection(s) need manual review`}><ul className="mt-1 list-disc pl-4">{rq.data.queue.map((r) => <li key={r.pick_id}>#{r.seq} {r.event_name}: {r.reasons.join("; ")}. <button className="text-accent underline" onClick={() => setFix({ id: r.pick_id, outcome: "void", reason: "" })}>Settle manually</button></li>)}</ul></Notice>}
      {q.isLoading ? <Loading /> : q.error ? <ErrorNote error={q.error} /> : <DataTable data={q.data!.picks} columns={cols} />}
      <TrackerView />
      <Dialog open={!!fix} onOpenChange={(o) => !o && setFix(null)} title="Correct a settlement">
        {fix && <div className="space-y-3">
          <Field label="Corrected outcome"><NativeSelect value={fix.outcome} onChange={(e) => setFix({ ...fix, outcome: e.target.value })}>{["win", "half_win", "push", "half_loss", "loss", "void"].map((o) => <option key={o} value={o}>{label(o)}</option>)}</NativeSelect></Field>
          <Field label="Reason (kept permanently)"><Textarea value={fix.reason} onChange={(e) => setFix({ ...fix, reason: e.target.value })} /></Field>
          {msg && <p className="text-sm text-neg">{msg}</p>}
          <div className="flex justify-end"><Button variant="primary" disabled={fix.reason.length < 5 || correct.isPending} onClick={() => correct.mutate(fix)}>Add correction</Button></div>
        </div>}
      </Dialog>
    </div>
  );
}

// ---------------------------------------------------------------- customers
type User = { id: string; email: string; role: string; country: string | null; disabled: boolean; created_at: string; last_login_at: string | null; plan: string; status: string; provider: string; period_end: string | null };
export function Customers() {
  const qc = useQueryClient();
  const [s, setS] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const q = useQuery({ queryKey: ["a-users", s], queryFn: () => api<{ users: User[] }>(A(`/users${qs({ q: s })}`)) });
  const done = { onSuccess: () => { setMsg(null); qc.invalidateQueries({ queryKey: ["a-users"] }); }, onError: (e: unknown) => setMsg(errText(e)) };
  const patch = useMutation({ mutationFn: ({ id, b }: { id: string; b: object }) => api(A(`/users/${id}`), { method: "PATCH", json: b }), ...done });
  const sub = useMutation({ mutationFn: ({ id, b }: { id: string; b: object }) => api(A(`/users/${id}/subscription`), { method: "POST", json: b }), ...done });
  const cols = col<User>((h) => h.columns([
    h.accessor("email", { header: "Email" }), h.accessor("country", { header: "Country" }), h.accessor("role", { header: "Role" }),
    h.accessor((r) => `${r.plan} / ${r.status}`, { id: "sub", header: "Subscription", cell: (i) => <span>{i.getValue()} <span className="text-xs text-muted">({i.row.original.provider})</span></span> }),
    h.accessor("created_at", { header: "Joined", cell: (i) => <span className="num text-muted">{when(i.getValue())}</span> }),
    h.display({ id: "act", header: "Actions", cell: (i) => { const u = i.row.original; return (
      <div className="flex flex-wrap gap-1">
        {u.provider !== "stripe" && (u.plan === "vip" && u.status === "active"
          ? <Button variant="ghost" onClick={() => sub.mutate({ id: u.id, b: { plan: "free", status: "none" } })}>Revoke VIP</Button>
          : <Button variant="ghost" onClick={() => sub.mutate({ id: u.id, b: { plan: "vip", status: "active", period_end: new Date(Date.now() + 30 * 864e5).toISOString() } })}>Grant 30d VIP</Button>)}
        <Button variant="ghost" onClick={() => patch.mutate({ id: u.id, b: { disabled: !u.disabled } })}>{u.disabled ? "Enable" : "Disable"}</Button>
      </div>); } }),
  ]));
  return (
    <div className="space-y-3">
      <PageHeader title="Customers" sub="Manual VIP grants are for support and testing and are not revenue. Stripe subscriptions are changed in Stripe." />
      <Input aria-label="Search email" placeholder="Search email" value={s} onChange={(e) => setS(e.target.value)} className="!w-64" />
      {msg && <Notice tone="neg" title="Not changed">{msg}</Notice>}
      {q.isLoading ? <Loading /> : q.error ? <ErrorNote error={q.error} /> : <DataTable data={q.data!.users} columns={cols} />}
    </div>
  );
}

// ---------------------------------------------------------------- pricing and settings
type PlanRow = { code: string; name: string; price_cents: number; currency: string; interval: string; provider_price_id: string | null };
export function Pricing() {
  const qc = useQueryClient();
  const plans = useQuery({ queryKey: ["a-plans"], queryFn: () => api<{ plans: PlanRow[] }>(A("/plans")) });
  const settings = useQuery({ queryKey: ["a-settings"], queryFn: () => api<Record<string, unknown>>(A("/settings")) });
  const [draft, setDraft] = useState<Record<string, { price: string; pid: string }>>({});
  const [msg, setMsg] = useState<string | null>(null);
  const price = useMutation({ mutationFn: ({ code, price, pid }: { code: string; price: string; pid: string }) => api<{ note: string }>(A(`/plans/${code}`), { method: "PUT", json: { price_cents: Math.round(Number(price) * 100), provider_price_id: pid || null } }), onSuccess: (r) => { setMsg(r.note); qc.invalidateQueries({ queryKey: ["a-plans"] }); qc.invalidateQueries({ queryKey: ["config"] }); }, onError: (e) => setMsg(errText(e)) });
  const put = useMutation({ mutationFn: (b: object) => api(A("/settings"), { method: "PUT", json: b }), onSuccess: () => { qc.invalidateQueries({ queryKey: ["a-settings"] }); qc.invalidateQueries({ queryKey: ["config"] }); }, onError: (e) => setMsg(errText(e)) });
  const s = settings.data;
  return (
    <div className="max-w-3xl space-y-4">
      <PageHeader title="Pricing and settings" />
      <Panel title="Plans">
        {plans.isLoading ? <Loading rows={2} /> : plans.data?.plans.map((p) => {
          const d = draft[p.code] ?? { price: (p.price_cents / 100).toFixed(2), pid: p.provider_price_id ?? "" };
          return (
            <div key={p.code} className="grid items-end gap-3 border-b border-line py-3 last:border-0 sm:grid-cols-[1fr_8rem_12rem_auto]">
              <div><p className="font-medium">{p.name}</p><p className="text-xs text-muted">{p.code} · {p.currency} / {p.interval}</p></div>
              <Field label="Price"><Input inputMode="decimal" value={d.price} disabled={p.code === "free"} onChange={(e) => setDraft({ ...draft, [p.code]: { ...d, price: e.target.value } })} /></Field>
              <Field label="Stripe price id"><Input value={d.pid} disabled={p.code === "free"} placeholder="price_… (test mode)" onChange={(e) => setDraft({ ...draft, [p.code]: { ...d, pid: e.target.value } })} /></Field>
              <Button disabled={p.code === "free" || price.isPending} onClick={() => price.mutate({ code: p.code, ...d })}>Save</Button>
            </div>
          );
        })}
        {msg && <p className="mt-2 text-sm text-muted" role="status">{msg}</p>}
      </Panel>
      <Panel title="Launch gates">
        {s && (
          <div className="space-y-3">
            <Switch label="Registration open" checked={!!s.registration_open} onChange={(v) => put.mutate({ registration_open: v })} />
            <Switch label="Paid content enabled (do not enable before legal review)" checked={!!s.paid_content_enabled} onChange={(v) => put.mutate({ paid_content_enabled: v })} />
            <Switch label="Payments enabled (test mode only until approved)" checked={!!s.payments_enabled} onChange={(v) => put.mutate({ payments_enabled: v })} />
            <div className="grid grid-cols-2 gap-3"><Field label="Minimum age"><Input type="number" min={18} defaultValue={String(s.min_age)} onBlur={(e) => put.mutate({ min_age: Number(e.target.value) })} /></Field>
              <Field label="Blocked countries (ISO codes, comma separated)"><Input defaultValue={(s.blocked_countries as string[]).join(", ")} onBlur={(e) => put.mutate({ blocked_countries: e.target.value.split(",").map((c) => c.trim().toUpperCase()).filter(Boolean) })} /></Field></div>
          </div>
        )}
      </Panel>
    </div>
  );
}

// ---------------------------------------------------------------- automation + audit
type Run = { source: string; started_at: string; status: string; rows_in: number; rows_written: number; error: string | null };
export function Automation() {
  const q = useQuery({ queryKey: ["a-runs"], queryFn: () => api<{ runs: Run[] }>(A("/runs")) });
  const cols = col<Run>((h) => h.columns([
    h.accessor("started_at", { header: "Started", cell: (i) => <span className="num text-muted">{when(i.getValue())}</span> }), h.accessor("source", { header: "Source" }),
    h.accessor("status", { header: "Status", cell: (i) => <Badge tone={i.getValue() === "ok" ? "pos" : i.getValue() === "failed" || i.getValue() === "blocked" ? "neg" : "warn"}>{label(i.getValue())}</Badge> }),
    h.accessor("rows_in", { header: "Rows in" }), h.accessor("rows_written", { header: "Written" }), h.accessor((r) => r.error ?? "", { id: "e", header: "Error", cell: (i) => <span className="text-xs text-muted">{i.getValue()}</span> }),
  ]));
  return <div className="space-y-3"><PageHeader title="Automation logs" sub="Recent ingestion runs in this database. The scheduled collector's own logs are in GitHub Actions." />{q.isLoading ? <Loading /> : q.error ? <ErrorNote error={q.error} /> : <DataTable data={q.data!.runs} columns={cols} empty="No runs recorded in this database yet." />}</div>;
}

type Aud = { at: string; actor: string | null; action: string; entity: string; entity_id: string | null; detail: unknown };
export function Audit() {
  const q = useQuery({ queryKey: ["a-audit"], queryFn: () => api<{ audit: Aud[] }>(A("/audit?limit=300")) });
  const cols = col<Aud>((h) => h.columns([
    h.accessor("at", { header: "When", cell: (i) => <span className="num text-muted">{when(i.getValue())}</span> }), h.accessor("action", { header: "Action" }), h.accessor("entity", { header: "Entity" }),
    h.accessor((r) => (r.detail ? JSON.stringify(r.detail) : ""), { id: "d", header: "Detail", cell: (i) => <span className="block max-w-md truncate text-xs text-muted" title={i.getValue()}>{i.getValue()}</span> }),
  ]));
  return <div className="space-y-3"><PageHeader title="Audit log" sub="Append-only. Entries cannot be edited or deleted." />{q.isLoading ? <Loading /> : q.error ? <ErrorNote error={q.error} /> : <DataTable data={q.data!.audit} columns={cols} />}</div>;
}
