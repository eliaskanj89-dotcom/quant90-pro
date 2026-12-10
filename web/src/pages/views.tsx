import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Lock } from "lucide-react";
import { lazy, Suspense, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, label, money, pct, qs, units, when } from "../lib/api";
import type { Pick, PickDetail, SportEvent, Tracker } from "../lib/api";
import { useSession } from "../lib/session";
import { Badge, Button, Empty, ErrorNote, Input, Loading, Locked, Notice, Panel, Select, Stat } from "../ui";
import { createColumnHelper, DataTable } from "../ui/DataTable";
import type { Col } from "../ui/DataTable";

const EquityChart = lazy(() => import("../ui/Chart"));

export const today = () => new Date().toISOString().slice(0, 10);

// ---------------------------------------------------------------- filters
export function useFilters() {
  const q = useQuery({ queryKey: ["filters"], queryFn: () => api<{ sports: Record<string, string[]> }>("/api/filters") });
  return q.data?.sports ?? {};
}

export function FilterBar({ sport, setSport, competition, setCompetition, children }: { sport: string; setSport: (v: string) => void; competition: string; setCompetition: (v: string) => void; children?: React.ReactNode }) {
  const sports = useFilters();
  const comps = sport ? sports[sport] ?? [] : Object.values(sports).flat();
  return (
    <div className="mb-4 flex flex-wrap items-center gap-2">
      <Select label="Sport" value={sport} onChange={(v) => { setSport(v); setCompetition(""); }} placeholder="All sports" options={Object.keys(sports).map((s) => ({ value: s, label: label(s) }))} />
      <Select label="Competition" value={competition} onChange={setCompetition} placeholder="All competitions" options={[...new Set(comps)].map((c) => ({ value: c, label: c }))} />
      {children}
    </div>
  );
}

// ---------------------------------------------------------------- events
const eh = createColumnHelper<typeof import("../ui/DataTable").features, SportEvent>();
const eventCols: Col<SportEvent>[] = eh.columns([
  eh.accessor("start_local", { header: "Start", cell: (i) => <span className="num text-muted">{i.getValue() ?? "TBC"}{i.row.original.start_tz ? "" : ""}</span> }),
  eh.accessor("competition", { header: "Competition" }),
  eh.accessor((r) => (r.home && r.away ? `${r.home} v ${r.away}` : r.name ?? "Event"), { id: "match", header: "Event", cell: (i) => <span className="font-medium">{i.getValue()}</span> }),
  eh.accessor((r) => (r.home_score == null ? "" : r.away_score == null ? `${r.home_score}` : `${r.home_score} - ${r.away_score}`), { id: "score", header: "Score", cell: (i) => <span className="num">{i.getValue() || "–"}</span> }),
  eh.accessor("status", { header: "Status", cell: (i) => <StatusBadge s={i.getValue()} /> }),
]) as Col<SportEvent>[];

export function StatusBadge({ s }: { s: string }) {
  const tone = s === "completed" ? "pos" : s === "scheduled" ? "neutral" : s === "result_pending" ? "warn" : s === "postponed" || s === "cancelled" || s === "abandoned" ? "neg" : "neutral";
  return <Badge tone={tone}>{s === "completed" ? "Final" : label(s)}</Badge>;
}

export function EventsView({ base }: { base: "" | "/app" }) {
  const [day, setDay] = useState(today());
  const [sport, setSport] = useState("");
  const [competition, setCompetition] = useState("");
  const nav = useNavigate();
  const q = useQuery({ queryKey: ["events", day, sport, competition], queryFn: () => api<{ events: SportEvent[]; data_mode: string }>(`/api/events${qs({ day, sport, competition })}`) });
  return (
    <div>
      <FilterBar sport={sport} setSport={setSport} competition={competition} setCompetition={setCompetition}>
        <Input type="date" aria-label="Date" value={day} onChange={(e) => setDay(e.target.value)} className="!w-40" />
      </FilterBar>
      {q.isLoading ? <Loading /> : q.error ? <ErrorNote error={q.error} /> : (
        <>
          <DataTable data={q.data!.events} columns={eventCols} empty="No stored events match this date and filter. That can mean no fixtures, or no connected source for it." onRow={(e) => nav(`${base}/events/${e.id}`)} />
          <p className="mt-2 text-xs text-muted">{q.data!.data_mode} Start times are as published by the source, in the competition's local time.</p>
        </>
      )}
    </div>
  );
}

export function EventPage() {
  const { id } = useParams();
  const { me } = useSession();
  const q = useQuery({ queryKey: ["event", id], queryFn: () => api<{ event: SportEvent; periods: { period: string; home: number | null; away: number | null }[]; stats: { entity: string; stat: string; value: number | null; source: string }[] }>(`/api/events/${id}`) });
  const vip = useQuery({ queryKey: ["analysis", id, me?.vip_access], enabled: !!me?.vip_access, queryFn: () => api<{ detail: { lines: { market: string; selection: string; line: number | null; odds_decimal: number | null; phase: string; source: string }[]; market_fair_probs: Record<string, number | string> | null; third_party_forecasts: { model: string; prob_home: number; source: string }[]; odds_snapshots: { snapshots: number; bookmakers: number; best_price: Record<string, number>; fair_probs: Record<string, number | string> | null } | null }; head_to_head: { head_to_head: { tally: Record<string, number>; count: number } } | null; generated_at: string }>(`/api/events/${id}/analysis`) });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorNote error={q.error} />;
  const { event: e, periods, stats } = q.data!;
  const byStat: Record<string, Record<string, number | null>> = {};
  stats.forEach((s) => { (byStat[s.stat] ||= {})[s.entity] = s.value; });
  const ents = [...new Set(stats.map((s) => s.entity))].slice(0, 2);
  return (
    <div className="space-y-5">
      <div><p className="text-sm text-muted">{e.competition} · {e.season} · {e.stage ?? ""}</p>
        <h1 className="mt-1 text-2xl font-semibold">{e.home && e.away ? `${e.home} v ${e.away}` : e.name}</h1>
        <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-muted"><span className="num">{e.date} {e.start_local ?? ""} {e.start_tz ?? ""}</span><StatusBadge s={e.status} />
          {e.home_score != null && <span className="num text-lg font-semibold text-ink">{e.home_score} - {e.away_score}</span>}</p></div>
      {periods.length > 0 && <Panel title="Score by period"><div className="num flex flex-wrap gap-x-6 gap-y-1 text-sm">{periods.map((p) => <span key={p.period}><span className="text-muted">{p.period}</span> {p.home ?? "–"}-{p.away ?? "–"}</span>)}</div></Panel>}
      {ents.length > 0 && <Panel title="Statistics (observed)"><table className="w-full text-sm"><thead className="text-left text-xs text-muted"><tr><th className="pb-1 font-medium">Statistic</th>{ents.map((n) => <th key={n} className="pb-1 text-right font-medium">{n}</th>)}</tr></thead>
        <tbody>{Object.entries(byStat).slice(0, 14).map(([k, v]) => <tr key={k} className="border-t border-line"><td className="py-1.5 text-muted">{label(k)}</td>{ents.map((n) => <td key={n} className="num py-1.5 text-right">{v[n] ?? "–"}</td>)}</tr>)}</tbody></table></Panel>}
      <Panel title="Detailed analysis" right={<Badge tone="accent">VIP</Badge>}>
        {!me ? <Empty><Lock className="mx-auto mb-2 h-4 w-4" />Log in with a VIP membership to see market prices, forecasts and head-to-head history.</Empty>
          : !me.vip_access ? <Empty><Lock className="mx-auto mb-2 h-4 w-4" />Detailed analysis is part of VIP. <Link className="text-accent underline" to="/membership">See membership</Link></Empty>
          : vip.isLoading ? <Loading rows={2} /> : vip.error ? <ErrorNote error={vip.error} /> : (
            <div className="space-y-4 text-sm">
              <div><h3 className="mb-1 font-medium">Observed market prices</h3>
                {vip.data!.detail.lines.length ? <table className="w-full"><tbody>{vip.data!.detail.lines.map((l, i) => <tr key={i} className="border-t border-line"><td className="py-1">{l.market} {l.selection} {l.line ?? ""}</td><td className="num text-right">{l.odds_decimal?.toFixed(2) ?? "–"}</td><td className="pl-3 text-xs text-muted">{l.phase} · {l.source}</td></tr>)}</tbody></table> : <p className="text-muted">No stored prices for this event.</p>}
                {vip.data!.detail.odds_snapshots && <p className="mt-1 text-xs text-muted">{vip.data!.detail.odds_snapshots.snapshots} snapshots from {vip.data!.detail.odds_snapshots.bookmakers} bookmakers.</p>}</div>
              <div><h3 className="mb-1 font-medium">Model and third-party estimates</h3>
                {vip.data!.detail.third_party_forecasts.length ? vip.data!.detail.third_party_forecasts.map((f) => <p key={f.model} className="num">{f.model}: home {pct(f.prob_home)} <span className="text-xs text-muted">({f.source}; an estimate, not a fact)</span></p>) : <p className="text-muted">None stored for this event.</p>}</div>
              {vip.data!.head_to_head && <div><h3 className="mb-1 font-medium">Head to head (stored results)</h3><p className="num text-muted">{vip.data!.head_to_head.head_to_head.count} meetings: {Object.entries(vip.data!.head_to_head.head_to_head.tally).map(([k, v]) => `${k} ${v}`).join(", ")}</p></div>}
              <p className="text-xs text-muted">Generated {when(vip.data!.generated_at)}. Observed values are separate from estimates.</p>
            </div>)}
      </Panel>
      <p className="text-xs text-muted">Source: {e.source}, retrieved {when(e.retrieved_at)}. {e.freshness === "historical" ? "Historical or delayed record." : "Scheduled fixture; not a live feed."}</p>
    </div>
  );
}

// ---------------------------------------------------------------- picks
const OUTCOME: Record<string, { text: string; tone: "pos" | "neg" | "neutral" | "warn" }> = {
  win: { text: "Won", tone: "pos" }, half_win: { text: "Half won", tone: "pos" }, loss: { text: "Lost", tone: "neg" }, half_loss: { text: "Half lost", tone: "neg" },
  push: { text: "Push", tone: "neutral" }, void: { text: "Void", tone: "neutral" }, pending: { text: "Pending", tone: "warn" },
};
export const OutcomeBadge = ({ o }: { o?: string }) => { const x = OUTCOME[o ?? "pending"] ?? OUTCOME.pending; return <Badge tone={x.tone}>{x.text}</Badge>; };

export function PicksView({ base, kind, settledOnly }: { base: "" | "/app"; kind?: "pick" | "parlay"; settledOnly?: boolean }) {
  const [sport, setSport] = useState("");
  const [competition, setCompetition] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const nav = useNavigate();
  const url = settledOnly ? "/api/results" : "/api/picks";
  const q = useQuery({ queryKey: [url, kind, sport, competition, from, to], queryFn: () => api<{ picks: Pick[]; vip_access: boolean; note: string; demo: boolean }>(`${url}${qs({ kind, sport, competition, date_from: from, date_to: to })}`) });
  const cols: Col<Pick>[] = (() => {
    const h = createColumnHelper<typeof import("../ui/DataTable").features, Pick>();
    return h.columns([
      h.accessor((r) => (r.locked ? "Members only" : r.event_name ?? ""), { id: "ev", header: "Event", cell: (i) => i.row.original.locked ? <Locked /> : <span className="font-medium">{i.getValue()}</span> }),
      h.accessor((r) => r.settlement?.outcome ?? "", { id: "out", header: "Result", cell: (i) => (i.row.original.locked ? "" : <OutcomeBadge o={i.row.original.settlement?.outcome} />) }),
      h.accessor("tier", { header: "Access", cell: (i) => <Badge tone={i.getValue() === "vip" ? "accent" : "neutral"}>{i.getValue() === "vip" ? "VIP" : "Free"}</Badge> }),
      h.accessor((r) => r.market ?? r.kind, { id: "market", header: "Market", cell: (i) => (i.row.original.locked ? "" : label(i.getValue())) }),
      h.accessor("competition", { header: "Competition" }),
      h.accessor("published_at", { header: "Published", cell: (i) => <span className="num text-muted">{when(i.getValue())}</span> }),
    ]) as Col<Pick>[];
  })();
  return (
    <div>
      <FilterBar sport={sport} setSport={setSport} competition={competition} setCompetition={setCompetition}>
        <Input type="date" aria-label="Published from" value={from} onChange={(e) => setFrom(e.target.value)} className="!w-40" />
        <Input type="date" aria-label="Published to" value={to} onChange={(e) => setTo(e.target.value)} className="!w-40" />
      </FilterBar>
      {q.isLoading ? <Loading /> : q.error ? <ErrorNote error={q.error} /> : (
        <>
          {q.data!.picks.length === 0 && <Notice title="Nothing published yet">Research is published only after an administrator approves it. Every published selection will appear here permanently, including the losing ones.</Notice>}
          {q.data!.picks.length > 0 && <DataTable data={q.data!.picks} columns={cols} onRow={(p) => (p.locked && !q.data!.vip_access ? nav("/membership") : nav(`${base}/picks/${p.id}`))} />}
          <p className="mt-2 text-xs text-muted">{q.data!.note}{!q.data!.vip_access && <> Locked rows are VIP research. <Link to="/membership" className="text-accent underline">Membership</Link></>}</p>
        </>
      )}
    </div>
  );
}

export function PickPage() {
  const { id } = useParams();
  const q = useQuery({ queryKey: ["pick", id], queryFn: () => api<PickDetail>(`/api/picks/${id}`) });
  if (q.isLoading) return <Loading />;
  if (q.error) return <Notice tone="warn" title="This research is for VIP members">{(q.error as Error).message}. <Link className="text-accent underline" to="/membership">See membership</Link></Notice>;
  const p = q.data!;
  return (
    <article className="space-y-5">
      <div><div className="flex flex-wrap items-center gap-2 text-sm text-muted"><span>{p.competition}</span><Badge tone={p.tier === "vip" ? "accent" : "neutral"}>{p.tier === "vip" ? "VIP" : "Free"}</Badge>{p.is_demo && <Badge tone="warn">DEMO</Badge>}</div>
        <h1 className="mt-1 text-2xl font-semibold">{p.title}</h1>
        <p className="mt-1 text-sm text-muted">{p.event_name} · scheduled {p.start_time ?? "TBC"} {p.event_date ?? ""} · published <span className="num">{when(p.published_at)}</span></p></div>
      <div className="grid gap-5 md:grid-cols-2">
        <Panel title="Observed (facts)" right={<Badge tone="neutral">Source: {p.observed.odds_source ?? "n/a"}</Badge>}>
          <dl className="grid grid-cols-2 gap-4"><Stat label="Selection" value={`${p.observed.selection ? label(p.observed.selection) : "Combined"}${p.observed.line != null ? ` ${p.observed.line}` : ""}`} />
            <Stat label="Observed odds" value={p.observed.odds.toFixed(2)} hint={`captured ${when(p.observed.odds_captured_at)}`} /></dl>
          {p.observed.legs.length > 0 && <table className="mt-4 w-full text-sm"><tbody>{p.observed.legs.map((l, i) => <tr key={i} className="border-t border-line"><td className="py-1.5">{l.event_name}</td><td className="text-muted">{label(l.market)} {l.selection}</td><td className="num text-right">{Number(l.odds).toFixed(2)}</td></tr>)}</tbody></table>}
          {p.observed.stats.length > 0 && <ul className="mt-4 space-y-1 text-sm">{p.observed.stats.map((s, i) => <li key={i} className="flex justify-between gap-3 border-t border-line pt-1"><span className="text-muted">{s.label}</span><span className="num">{s.value}</span></li>)}</ul>}
        </Panel>
        <Panel title="Model estimate (not a fact)">
          {p.model_estimate ? <dl className="grid grid-cols-2 gap-4"><Stat label="Probability" value={pct(p.model_estimate.probability)} hint={p.model_estimate.name ?? ""} />
            <Stat label="Uncertainty interval" value={`${pct(p.model_estimate.interval[0], 0)} to ${pct(p.model_estimate.interval[1], 0)}`} hint="range the estimate could plausibly take" /></dl> : <p className="text-sm text-muted">No model estimate was published for this entry.</p>}
          {p.validation_note && <p className="mt-4 text-sm text-muted"><span className="font-medium text-ink">Validation: </span>{p.validation_note}</p>}
        </Panel>
      </div>
      <Panel title="Research rationale"><p className="whitespace-pre-line text-sm leading-6">{p.rationale}</p><p className="mt-3 text-xs text-muted">Sources: {p.sources.join(", ")}</p></Panel>
      <Panel title="Settlement"><div className="flex flex-wrap items-center gap-4"><OutcomeBadge o={p.settlement?.outcome} />
        {p.settlement?.profit_units != null && <span className="num text-sm">{units(p.settlement.profit_units)} at the originally observed odds</span>}
        {p.settlement?.closing_odds && <span className="num text-sm text-muted">closing price {p.settlement.closing_odds.toFixed(2)}</span>}
        {p.settlement?.corrected && <Badge tone="warn">Corrected, see audit trail</Badge>}</div>
        <p className="mt-3 break-all text-xs text-muted">Permanent record #{p.seq} · hash {p.record_hash}</p></Panel>
    </article>
  );
}

// ---------------------------------------------------------------- tracker
export function TrackerView() {
  const q = useQuery({ queryKey: ["tracker"], queryFn: () => api<Tracker>("/api/tracker") });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorNote error={q.error} />;
  const t = q.data!, o = t.overall;
  const groupCols = (): Col<[string, Tracker["overall"]]>[] => {
    const h = createColumnHelper<typeof import("../ui/DataTable").features, [string, Tracker["overall"]]>();
    return h.columns([
      h.accessor((r) => r[0], { id: "k", header: "Group", cell: (i) => label(i.getValue()) }),
      h.accessor((r) => r[1].published, { id: "n", header: "Published" }),
      h.accessor((r) => r[1].settled, { id: "s", header: "Settled" }),
      h.accessor((r) => r[1].units_profit, { id: "u", header: "Units", cell: (i) => <span className={i.getValue() >= 0 ? "text-pos" : "text-neg"}>{units(i.getValue())}</span> }),
      h.accessor((r) => r[1].roi ?? -9, { id: "roi", header: "Return per unit", cell: (i) => (i.getValue() === -9 ? "n/a" : pct(i.getValue())) }),
      h.accessor((r) => r[1].max_drawdown_units, { id: "dd", header: "Max drawdown", cell: (i) => `${i.getValue().toFixed(2)}u` }),
    ]) as Col<[string, Tracker["overall"]]>[];
  };
  return (
    <div className="space-y-5">
      {t.includes_demo && <Notice tone="warn" title="Demo data">These figures come from flagged demonstration entries, not real selections.</Notice>}
      <Notice title="How to read this">{t.basis}</Notice>
      <Panel title="All published selections">
        <dl className="grid grid-cols-2 gap-5 sm:grid-cols-3 lg:grid-cols-6">
          <Stat label="Published" value={o.published} hint={`${o.pending} pending`} />
          <Stat label="Settled" value={o.settled} hint={`${o.wins} won, ${o.losses} lost, ${o.pushes} push, ${o.void} void`} />
          <Stat label="Hit rate" value={pct(o.hit_rate)} />
          <Stat label="Units" value={units(o.units_profit)} tone={o.units_profit >= 0 ? "pos" : "neg"} hint="1 unit per selection" />
          <Stat label="Return per unit" value={pct(o.roi)} hint={t.roi_interval_95 ? `95% range ${pct(t.roi_interval_95[0], 0)} to ${pct(t.roi_interval_95[1], 0)}` : "range shown from 30 settled"} />
          <Stat label="Max drawdown" value={`${o.max_drawdown_units.toFixed(2)}u`} />
        </dl>
      </Panel>
      <Notice tone={t.validation.edge_claim_permitted ? "info" : "warn"} title={`Sample size: ${t.validation.settled} settled of ${t.validation.min_settled_for_any_claim} needed before any claim`}>{t.validation.statement}</Notice>
      <Panel title="Cumulative units (settled selections, in publication order)">
        {t.equity_curve.length ? <Suspense fallback={<Loading rows={3} />}><EquityChart points={t.equity_curve} /></Suspense> : <Empty>No settled selections yet.</Empty>}
      </Panel>
      <div className="grid gap-5 lg:grid-cols-2">
        <Panel title="By sport"><DataTable data={Object.entries(t.by_sport)} columns={groupCols()} empty="No data yet." /></Panel>
        <Panel title="By market"><DataTable data={Object.entries(t.by_market)} columns={groupCols()} empty="No data yet." /></Panel>
      </div>
      <Panel title="Closing-line comparison">
        {o.closing_line_comparison.n ? <p className="num text-sm">Across {o.closing_line_comparison.n} single moneyline selections with a stored closing line, the observed price averaged {pct(o.closing_line_comparison.mean_price_vs_close)} {(o.closing_line_comparison.mean_price_vs_close ?? 0) >= 0 ? "above" : "below"} the closing price.</p> : <p className="text-sm text-muted">Not available yet: no settled selection has a stored closing line.</p>}
        <p className="mt-2 text-xs text-muted">{o.closing_line_comparison.note}</p>
      </Panel>
      <p className="text-xs text-muted">Corrections are never silent: a corrected settlement is a new record that supersedes the old one and appears in the audit log.</p>
    </div>
  );
}

export function PriceCard({ vip, price, cur, interval }: { vip: boolean; price: number; cur: string; interval: string }) {
  return <span className="num text-3xl font-semibold">{vip ? money(price, cur) : "$0"}<span className="text-sm font-normal text-muted"> /{interval}</span></span>;
}
export const GoLink = ({ to, children }: { to: string; children: React.ReactNode }) => <Link to={to} className="inline-flex items-center gap-1 text-sm font-medium text-accent hover:underline">{children}<ArrowRight className="h-3.5 w-3.5" /></Link>;
export const ButtonLinkProxy = Button;
