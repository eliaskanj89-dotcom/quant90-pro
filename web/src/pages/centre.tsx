import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, Lock, Search } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, label, pct, qs, when } from "../lib/api";
import type { EventCtx, FormRes, FormSummary, ModelRecord, Probs, SportEvent, TeamProfile, VipCtx } from "../lib/api";
import { useSession } from "../lib/session";
import { Badge, Button, Empty, ErrorNote, Input, Loading, Notice, PageHeader, Panel, Select, Tabs } from "../ui";
import { createColumnHelper, DataTable } from "../ui/DataTable";
import type { Col } from "../ui/DataTable";
import { useFilters } from "./views";

const iso = (d: Date) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
const shift = (day: string, n: number) => { const d = new Date(day + "T12:00:00"); d.setDate(d.getDate() + n); return iso(d); };
const nice = (day: string) => new Date(day + "T12:00:00").toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short", year: "numeric" });
const title = (e: { home: string | null; away: string | null; name: string | null }) => (e.home && e.away ? `${e.home} v ${e.away}` : e.name ?? "Event");
const teamLink = (sport: string, name: string) => `/teams/${sport}/${encodeURIComponent(name)}`;

export function StatusText({ e }: { e: SportEvent }) {
  const tone = e.status === "completed" ? "pos" : e.status === "scheduled" ? "neutral" : "warn";
  return <Badge tone={tone}>{e.status === "completed" ? "Final" : label(e.status)}</Badge>;
}

// ------------------------------------------------------------ event centre
export function EventCenter({ base, initialDay }: { base: "" | "/app"; initialDay?: string }) {
  const [day, setDay] = useState(initialDay ?? iso(new Date()));
  const [sport, setSport] = useState("");
  const [competition, setCompetition] = useState("");
  const [search, setSearch] = useState("");
  const sports = useFilters();
  const nav = useNavigate();
  const q = useQuery({ queryKey: ["events", day, sport, competition], queryFn: () => api<{ events: SportEvent[]; data_mode: string; nearest_days: { previous: string | null; next: string | null } | null }>(`/api/events${qs({ day, sport, competition })}`) });
  const teams = useQuery({ queryKey: ["search", search], enabled: search.trim().length >= 2, queryFn: () => api<{ teams: { sport: string; name: string }[] }>(`/api/search${qs({ q: search.trim() })}`) });
  const sportKeys = Object.keys(sports);
  const comps = sport ? sports[sport] ?? [] : [...new Set(Object.values(sports).flat())];
  const groups = new Map<string, SportEvent[]>();
  (q.data?.events ?? []).filter((e) => !search.trim() || title(e).toLowerCase().includes(search.trim().toLowerCase())).forEach((e) => { const k = `${e.sport}|${e.competition}`; groups.set(k, [...(groups.get(k) ?? []), e]); });
  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <div className="flex items-center rounded-md border border-line bg-surface">
          <Button variant="ghost" aria-label="Previous day" onClick={() => setDay(shift(day, -1))}><ChevronLeft className="h-4 w-4" /></Button>
          <Input type="date" aria-label="Date" value={day} onChange={(e) => e.target.value && setDay(e.target.value)} className="!w-40 !border-0" />
          <Button variant="ghost" aria-label="Next day" onClick={() => setDay(shift(day, 1))}><ChevronRight className="h-4 w-4" /></Button>
        </div>
        <Button onClick={() => setDay(iso(new Date()))}>Today</Button>
        <div className="relative ml-auto w-full sm:w-64"><Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-muted" aria-hidden /><Input aria-label="Find a team or event" placeholder="Find a team" value={search} onChange={(e) => setSearch(e.target.value)} className="!pl-8" /></div>
      </div>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <div className="flex flex-wrap gap-1" role="group" aria-label="Sport">
          {[["", "All"], ...sportKeys.map((s) => [s, label(s)])].map(([v, t]) => <button key={v} aria-pressed={sport === v} onClick={() => { setSport(v); setCompetition(""); }} className={`h-8 rounded-md border px-3 text-sm ${sport === v ? "border-accent bg-accent/10 font-medium text-accent" : "border-line text-muted hover:text-ink"}`}>{t}</button>)}
        </div>
        <Select label="Competition" value={competition} onChange={setCompetition} placeholder="All competitions" options={comps.map((c) => ({ value: c, label: c }))} />
      </div>
      {teams.data && teams.data.teams.length > 0 && <p className="mb-3 text-sm text-muted">Team pages: {teams.data.teams.slice(0, 6).map((t, i) => <span key={t.sport + t.name}>{i > 0 && ", "}<Link className="text-accent hover:underline" to={teamLink(t.sport, t.name)}>{t.name}</Link></span>)}</p>}
      <h2 className="mb-2 text-sm font-medium text-muted">{nice(day)}</h2>
      {q.isLoading ? <Loading /> : q.error ? <ErrorNote error={q.error} /> : groups.size === 0 ? (
        <Empty>
          <p>No stored events for this day and filter. That means no fixtures in our sources, not that nothing was played.</p>
          {q.data?.nearest_days && <p className="mt-3 flex flex-wrap justify-center gap-2">
            {q.data.nearest_days.previous && <Button onClick={() => setDay(q.data!.nearest_days!.previous!)}>Previous day with events: {nice(q.data.nearest_days.previous)}</Button>}
            {q.data.nearest_days.next && <Button onClick={() => setDay(q.data!.nearest_days!.next!)}>Next day with events: {nice(q.data.nearest_days.next)}</Button>}</p>}
        </Empty>
      ) : (
        <div className="space-y-4">
          {[...groups.entries()].map(([k, evs]) => {
            const [sp, comp] = k.split("|");
            return (
              <section key={k} className="overflow-hidden rounded-md border border-line bg-surface">
                <h3 className="flex items-center gap-2 border-b border-line bg-raised px-3 py-2 text-sm font-medium">{comp}<span className="text-xs font-normal text-muted">{label(sp)}</span></h3>
                <ul className="divide-y divide-line text-sm">
                  {evs.map((e) => (
                    <li key={e.id}>
                      <button onClick={() => nav(`${base}/events/${e.id}`)} className="grid w-full grid-cols-[3.5rem_1fr_auto] items-center gap-3 px-3 py-2.5 text-left hover:bg-raised/60">
                        <span className="num text-xs text-muted">{e.start_local ?? "–"}</span>
                        <span className="min-w-0">{e.home && e.away ? <><span className="block truncate">{e.home}</span><span className="block truncate">{e.away}</span></> : <span className="block truncate">{e.name}</span>}</span>
                        <span className="flex items-center gap-3">{e.home_score != null && e.away_score != null && <span className="num text-right font-semibold"><span className="block">{e.home_score}</span><span className="block">{e.away_score}</span></span>}<StatusText e={e} /></span>
                      </button>
                    </li>
                  ))}
                </ul>
              </section>
            );
          })}
        </div>
      )}
      <p className="mt-3 text-xs text-muted">{q.data?.data_mode} Times are as published by the source. Data is stored history and scheduled polling, never a live feed.</p>
    </div>
  );
}

// ------------------------------------------------------------ small parts
const RES_TONE = { W: "text-pos border-pos/40", D: "text-muted border-line", L: "text-neg border-neg/40" } as const;
export const FormChips = ({ s }: { s: string }) => <span className="inline-flex gap-1" aria-label={`Recent form ${s.split("").join(" ")}`}>{s.split("").map((c, i) => <span key={i} className={`grid h-6 w-6 place-items-center rounded-sm border text-xs font-semibold ${RES_TONE[c as "W"]}`}>{c}</span>)}</span>;

function ResultsTable({ rows, sport }: { rows: FormRes[]; sport: string }) {
  const nav = useNavigate();
  const h = createColumnHelper<typeof import("../ui/DataTable").features, FormRes>();
  const cols = h.columns([
    h.accessor("date", { header: "Date", cell: (i) => <span className="num text-muted">{i.getValue()}</span> }),
    h.accessor("competition", { header: "Competition" }),
    h.accessor((r) => `${r.venue === "H" ? "v" : "at"} ${r.opponent}`, { id: "opp", header: "Opponent", cell: (i) => <Link className="hover:underline" to={teamLink(sport, i.row.original.opponent)}>{i.getValue()}</Link> }),
    h.accessor((r) => `${r.for}-${r.against}`, { id: "score", header: "Score", cell: (i) => <span className="num">{i.getValue()}</span> }),
    h.accessor("result", { header: "", cell: (i) => <FormChips s={i.getValue()} /> }),
  ]) as Col<FormRes>[];
  return <DataTable data={rows} columns={cols} onRow={(r) => nav(`/events/${r.id}`)} />;
}

function Unavailable({ items }: { items: Record<string, string> }) {
  return <ul className="space-y-1 text-xs text-muted">{Object.entries(items).map(([k, v]) => <li key={k}><span className="font-medium text-ink">{label(k)}: not available.</span> {v}</li>)}</ul>;
}

function Bars({ rows }: { rows: { name: string; model?: number; market?: number }[] }) {
  return (
    <div className="space-y-3" role="table" aria-label="Model estimate and market-implied probability">
      {rows.map((r) => (
        <div key={r.name} role="row" className="grid grid-cols-[5.5rem_1fr] items-center gap-3 text-sm">
          <span role="rowheader">{r.name}</span>
          <div className="space-y-1">
            {r.model != null && <div className="flex items-center gap-2"><div className="h-2 flex-1 rounded-sm bg-raised"><div className="h-2 rounded-sm bg-accent" style={{ width: `${Math.round(r.model * 100)}%` }} /></div><span className="num w-24 text-xs">Model {pct(r.model, 0)}</span></div>}
            {r.market != null && <div className="flex items-center gap-2"><div className="h-2 flex-1 rounded-sm bg-raised"><div className="h-2 rounded-sm bg-muted" style={{ width: `${Math.round(r.market * 100)}%` }} /></div><span className="num w-24 text-xs">Market {pct(r.market, 0)}</span></div>}
          </div>
        </div>
      ))}
    </div>
  );
}

// ------------------------------------------------------------ event page
export function EventPage() {
  const { id } = useParams();
  const { me } = useSession();
  const [tab, setTab] = useState("summary");
  const [allStats, setAllStats] = useState(false);
  const q = useQuery({ queryKey: ["event", id], queryFn: () => api<EventCtx>(`/api/events/${id}`) });
  const vip = useQuery({ queryKey: ["analysis", id, me?.vip_access], enabled: !!me?.vip_access && (tab === "market" || tab === "forecast"), queryFn: () => api<VipCtx>(`/api/events/${id}/analysis`) });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorNote error={q.error} />;
  const c = q.data!, e = c.event;
  const pivot = new Map<string, { home?: number | null; away?: number | null }>();
  c.stats.forEach((s) => { const side = s.side ?? "home"; const r = pivot.get(s.stat) ?? {}; (r as Record<string, number | null>)[side === "away" ? "away" : "home"] = s.value; pivot.set(s.stat, r); });
  const stats = [...pivot.entries()];
  const lock = (what: string) => <Empty><Lock className="mx-auto mb-2 h-4 w-4" />{what} is part of VIP. {me ? <Link className="text-accent underline" to="/membership">See membership</Link> : <><Link className="text-accent underline" to="/login">Log in</Link> or <Link className="text-accent underline" to="/membership">see membership</Link></>}</Empty>;
  return (
    <div className="space-y-5">
      <div>
        <p className="text-sm text-muted">{e.competition} · {e.season}{e.stage ? ` · ${e.stage}` : ""}</p>
        <div className="mt-2 grid grid-cols-[1fr_auto_1fr] items-center gap-3 rounded-md border border-line bg-surface p-4 text-center sm:gap-6">
          {e.home && e.away ? <Link className="text-lg font-semibold hover:underline sm:text-xl" to={teamLink(e.sport, e.home)}>{e.home}</Link> : <span className="col-span-3 text-xl font-semibold">{e.name}</span>}
          {e.home && e.away && <div><p className="num text-3xl font-semibold">{e.home_score != null ? `${e.home_score} – ${e.away_score}` : "v"}</p><p className="mt-1"><StatusText e={e} /></p></div>}
          {e.home && e.away && <Link className="text-lg font-semibold hover:underline sm:text-xl" to={teamLink(e.sport, e.away)}>{e.away}</Link>}
        </div>
        <p className="mt-2 text-sm text-muted"><span className="num">{e.date} {e.start_local ?? ""}</span>{e.result_note ? ` · ${e.result_note}` : ""}</p>
      </div>
      <Tabs value={tab} onChange={setTab} tabs={[{ value: "summary", label: "Summary" }, { value: "form", label: "Form" }, { value: "h2h", label: "Head to head" }, { value: "market", label: "Market" }, { value: "forecast", label: "Forecast" }]} />
      {tab === "summary" && (
        <div className="space-y-4">
          {c.form && <Panel title="Recent form (last 5 before this match)"><div className="grid gap-3 text-sm sm:grid-cols-2"><div><p className="mb-1 text-muted">{e.home}</p><FormChips s={c.form.home.string || "–"} /></div><div><p className="mb-1 text-muted">{e.away}</p><FormChips s={c.form.away.string || "–"} /></div></div></Panel>}
          {stats.length > 0 ? <Panel title="Match statistics (observed)"><table className="w-full text-sm"><thead className="text-xs text-muted"><tr><th className="pb-1 text-left font-medium">Statistic</th><th className="pb-1 text-right font-medium">{e.home ?? "Home"}</th><th className="pb-1 text-right font-medium">{e.away ?? "Away"}</th></tr></thead>
            <tbody>{stats.slice(0, allStats ? 60 : 8).map(([k, v]) => <tr key={k} className="border-t border-line"><td className="py-1.5 text-muted">{label(k)}</td><td className="num py-1.5 text-right">{v.home ?? "–"}</td><td className="num py-1.5 text-right">{v.away ?? "–"}</td></tr>)}</tbody></table>
            {stats.length > 8 && <Button variant="ghost" className="mt-2" onClick={() => setAllStats(!allStats)}>{allStats ? "Show fewer" : `Show all ${stats.length} statistics`}</Button>}</Panel>
            : <p className="text-sm text-muted">Match statistics are not available for this event in our sources.</p>}
          <Panel title="Not available"><Unavailable items={c.unavailable} /></Panel>
        </div>
      )}
      {tab === "form" && (c.form ? <div className="space-y-4">{([["home", e.home], ["away", e.away]] as const).map(([k, n]) => { const f: FormSummary = c.form![k]; return (
        <Panel key={k} title={n ?? k} right={f.points_per_game != null ? <span className="text-xs text-muted">{f.points_per_game} points per game · {f.goals_for_avg} scored · {f.goals_against_avg} conceded</span> : undefined}><ResultsTable rows={f.matches} sport={e.sport} /></Panel>); })}<p className="text-xs text-muted">{c.as_of}</p></div> : <Empty>Form needs two named teams.</Empty>)}
      {tab === "h2h" && (c.head_to_head ? <Panel title={`${c.head_to_head.a} v ${c.head_to_head.b}, last ${c.head_to_head.n} meetings on file`}>
        <p className="mb-3 text-sm"><span className="num">{c.head_to_head.a_wins}</span> {c.head_to_head.a} wins · <span className="num">{c.head_to_head.draws}</span> draws · <span className="num">{c.head_to_head.b_wins}</span> {c.head_to_head.b} wins</p>
        {c.head_to_head.n ? <ResultsTable rows={c.head_to_head.matches} sport={e.sport} /> : <Empty>No earlier meetings are stored.</Empty>}{c.head_to_head.note && <p className="mt-2 text-xs text-muted">{c.head_to_head.note}</p>}</Panel> : <Empty>Head to head needs two named teams.</Empty>)}
      {(tab === "market" || tab === "forecast") && (!me?.vip_access ? lock(tab === "market" ? "Historical market comparison" : "The forecast explanation") : vip.isLoading ? <Loading rows={3} /> : vip.error ? <ErrorNote error={vip.error} /> : tab === "market" ? <MarketTab v={vip.data!} /> : <ForecastTab v={vip.data!} e={e} />)}
      <p className="text-xs text-muted">Sources: {c.sources.join(", ")}. {e.freshness === "historical" ? "Historical record." : "Scheduled fixture; not a live feed."} {e.retrieved_at ? `Retrieved ${when(e.retrieved_at)}.` : ""}</p>
    </div>
  );
}

function MarketTab({ v }: { v: VipCtx }) {
  const m = v.market_history;
  if (m.unavailable || !m.rows?.length) return <Empty>{m.unavailable ?? "No stored prices for this event."}</Empty>;
  const fx = m.rows.some((r) => r.bookmaker);
  const byBook = new Map<string, Record<string, NonNullable<typeof m.rows>[number]>>();
  m.rows.forEach((r) => { if (r.bookmaker) byBook.set(r.bookmaker, { ...(byBook.get(r.bookmaker) ?? {}), [r.phase]: r }); });
  return (
    <div className="space-y-4">
      <Panel title="Observed prices">
        {fx ? <div className="overflow-x-auto"><table className="w-full min-w-[480px] text-sm"><thead className="text-left text-xs text-muted"><tr><th className="pb-1 font-medium">Bookmaker</th><th className="pb-1 font-medium">Stage</th><th className="pb-1 text-right font-medium">Home</th><th className="pb-1 text-right font-medium">Draw</th><th className="pb-1 text-right font-medium">Away</th><th className="pb-1 text-right font-medium">Margin</th></tr></thead>
          <tbody>{m.rows.map((r, i) => <tr key={i} className="border-t border-line"><td className="py-1.5">{r.bookmaker}</td><td className="py-1.5 text-muted">{label(r.phase)}</td>{["H", "D", "A"].map((k) => <td key={k} className="num py-1.5 text-right">{r.odds?.[k]?.toFixed(2)} <span className="text-xs text-muted">{pct(r.implied_fair?.[k], 0)}</span></td>)}<td className="num py-1.5 text-right text-muted">{pct(r.overround, 1)}</td></tr>)}</tbody></table></div>
          : <table className="w-full text-sm"><tbody>{m.rows.map((r, i) => <tr key={i} className="border-t border-line"><td className="py-1.5">{label(r.market ?? "")} {r.selection} {r.line ?? ""}</td><td className="num text-right">{r.odds_decimal?.toFixed(2) ?? "–"}</td><td className="pl-3 text-xs text-muted">{r.phase} · {r.source}</td></tr>)}</tbody></table>}
        <p className="mt-2 text-xs text-muted">Percentages are fair probabilities after removing the bookmaker margin ({m.method}). {m.timestamps}</p>
      </Panel>
      {fx && <Panel title="Movement between stages">{[...byBook.entries()].filter(([, p]) => p.pre_match_snapshot && p.closing).map(([b, p]) => <p key={b} className="num text-sm">{b}: home {pct(p.pre_match_snapshot!.implied_fair?.H, 1)} → {pct(p.closing!.implied_fair?.H, 1)}, draw {pct(p.pre_match_snapshot!.implied_fair?.D, 1)} → {pct(p.closing!.implied_fair?.D, 1)}, away {pct(p.pre_match_snapshot!.implied_fair?.A, 1)} → {pct(p.closing!.implied_fair?.A, 1)}</p>)}{![...byBook.values()].some((p) => p.pre_match_snapshot && p.closing) && <p className="text-sm text-muted">Only one price stage is stored for this match, so no movement can be shown.</p>}</Panel>}
    </div>
  );
}

function ForecastTab({ v, e }: { v: VipCtx; e: SportEvent }) {
  const f = v.forecast;
  if (!f.available) return <Empty>No forecast for this event. {f.reason}</Empty>;
  const names: [string, string][] = e.sport === "football" ? [["H", `${e.home} win`], ["D", "Draw"], ["A", `${e.away} win`]] : [["home", `${e.home}`], ["away", `${e.away}`]];
  const rows = names.map(([k, n]) => ({ name: n, model: (f.estimate as Probs)[k] as number, market: f.market_implied ? ((f.market_implied as Probs)[k] as number | undefined) : undefined }));
  return (
    <div className="space-y-4">
      <Notice tone="warn" title="Research estimate, not a recommendation">{f.label}</Notice>
      <Panel title="Model estimate and market"><Bars rows={rows} /></Panel>
      <Panel title="How this estimate was made"><ol className="list-decimal space-y-2 pl-5 text-sm">{f.explanation!.map((x, i) => <li key={i}>{x}</li>)}</ol></Panel>
      <Panel title="How far to trust it"><p className="text-sm">{f.reliability?.statement}</p><p className="mt-2 text-xs text-muted"><Link className="text-accent hover:underline" to="/model-record">See the full model-versus-market record</Link></p></Panel>
    </div>
  );
}

// ------------------------------------------------------------ team page
export function TeamPage() {
  const { sport, name } = useParams();
  const q = useQuery({ queryKey: ["team", sport, name], queryFn: () => api<TeamProfile>(`/api/teams/${sport}/${encodeURIComponent(name!)}`) });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorNote error={q.error} />;
  const t = q.data!;
  const split = (s: TeamProfile["home"]) => s.n ? `${s.n} matches · ${pct(s.win_rate, 0)} won · ${s.goals_for_avg} scored · ${s.goals_against_avg} conceded` : "No matches on file";
  return (
    <div className="space-y-5">
      <PageHeader title={t.name} sub={`${label(t.sport)} · ${t.competitions.slice(0, 4).join(", ")} · ${t.matches_on_file} results on file since ${t.first_result_on_file}`} />
      <div className="grid gap-4 md:grid-cols-3">
        <Panel title="Last 10"><FormChips s={t.form.string || "–"} /><p className="num mt-3 text-sm text-muted">{t.form.points_per_game} points per game</p></Panel>
        <Panel title="Home (last 60)"><p className="text-sm">{split(t.home)}</p></Panel>
        <Panel title="Away (last 60)"><p className="text-sm">{split(t.away)}</p></Panel>
      </div>
      <Panel title="Recent results"><ResultsTable rows={t.recent} sport={t.sport} /></Panel>
      {t.upcoming.length > 0 && <Panel title="Upcoming">{t.upcoming.map((e) => <p key={e.id} className="text-sm"><Link className="hover:underline" to={`/events/${e.id}`}>{title(e)}</Link> <span className="text-muted">{e.date}</span></p>)}</Panel>}
      <Panel title="Not available"><Unavailable items={t.unavailable} /></Panel>
    </div>
  );
}

// ------------------------------------------------------------ model record
export function ModelRecordPage() {
  const q = useQuery({ queryKey: ["model-record"], queryFn: () => api<ModelRecord>("/api/model-record") });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorNote error={q.error} />;
  const r = q.data!;
  if (!r.available) return <><PageHeader title="Model record" /><Empty>{r.reason}</Empty></>;
  const h = createColumnHelper<typeof import("../ui/DataTable").features, NonNullable<ModelRecord["models"]>[number]>();
  const cols = h.columns([
    h.accessor("model", { header: "Model" }), h.accessor("log_loss", { header: "Log-loss" }), h.accessor("brier", { header: "Brier" }),
    h.accessor((m) => (m.gap_vs_closing_market == null ? "reference" : `${m.gap_vs_closing_market > 0 ? "+" : ""}${m.gap_vs_closing_market.toFixed(4)} (${m.ci95![0].toFixed(3)} to ${m.ci95![1].toFixed(3)})`), { id: "gap", header: "Gap to closing market (95% interval)", cell: (i) => <span className="num">{i.getValue()}</span> }),
    h.accessor("verdict", { header: "Verdict", cell: (i) => <Badge tone={i.getValue() === "model better" ? "pos" : i.getValue() === "market better" ? "neg" : "neutral"}>{label(i.getValue())}</Badge> }),
  ]) as Col<NonNullable<ModelRecord["models"]>[number]>[];
  return (
    <div className="space-y-5">
      <PageHeader title="Model versus market" sub={`Top-five leagues, ${r.matches?.toLocaleString()} matches tested from ${r.test_from}. Run ${r.created_at ? when(r.created_at) : ""}.`} />
      <Notice title="Plain reading">{r.headline} A positive gap means the model was less accurate than the closing market. On this evidence the market is a better forecaster than our models, so none of them is offered as a source of profit.</Notice>
      {r.warnings?.map((w) => <Notice key={w} tone="warn" title="Data-quality warning">{w}</Notice>)}
      <DataTable data={r.models!} columns={cols} />
      <Panel title="Hypothetical bets with fixed rules (no real money)">
        <table className="w-full text-sm"><thead className="text-left text-xs text-muted"><tr><th className="pb-1 font-medium">Model</th><th className="pb-1 text-right font-medium">Bets</th><th className="pb-1 text-right font-medium">Return per unit staked (95% interval)</th></tr></thead>
          <tbody>{Object.entries(r.paper_bets ?? {}).map(([m, b]) => <tr key={m} className="border-t border-line"><td className="py-1.5">{m}</td><td className="num py-1.5 text-right">{b.n_bets.toLocaleString()}</td><td className="num py-1.5 text-right">{pct(b.roi, 1)} ({pct(b.roi_ci95[0], 1)} to {pct(b.roi_ci95[1], 1)})</td></tr>)}</tbody></table>
        <p className="mt-2 text-xs text-muted">{r.paper_note}</p>
      </Panel>
    </div>
  );
}

// ------------------------------------------------------------ prospective archive
import type { Prospective, PfRow } from "../lib/api";
const probText = (p: PfRow["probs"]) => (p ? Object.entries(p).map(([k, v]) => `${k === "home" ? "Home" : k === "away" ? "Away" : k} ${pct(v, 0)}`).join(" · ") : "—");

export function ForecastArchivePage() {
  const q = useQuery({ queryKey: ["prospective"], queryFn: () => api<Prospective>("/api/prospective") });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorNote error={q.error} />;
  const d = q.data!;
  const cols = createColumnHelper<typeof import("../ui/DataTable").features, PfRow & { result?: string | null }>();
  const rowCols = cols.columns([
    cols.accessor("event_date", { header: "Date", cell: (i) => <span className="num text-muted">{i.getValue()}</span> }),
    cols.accessor((r) => `${r.home} v ${r.away}`, { id: "ev", header: "Event", cell: (i) => <Link className="hover:underline" to={`/events/${i.row.original.event_ref}`}>{i.getValue()}</Link> }),
    cols.accessor("model", { header: "Model" }),
    cols.accessor((r) => (r.probs ? probText(r.probs) : `Abstained: ${r.abstain_reason}`), { id: "p", header: "Recorded forecast", cell: (i) => <span className="num text-xs">{i.getValue()}</span> }),
    cols.accessor((r) => (r.market ? `Home ${pct(r.market.home as number, 0)} · Away ${pct(r.market.away as number, 0)}` : "none stored"), { id: "m", header: "Market at the time", cell: (i) => <span className="num text-xs text-muted">{i.getValue()}</span> }),
    cols.accessor((r) => r.issued_at, { id: "t", header: "Recorded", cell: (i) => <span className="num text-xs text-muted">{when(i.getValue())}</span> }),
  ]) as Col<PfRow & { result?: string | null }>[];
  const pastCols = [...rowCols.slice(0, 3), ...cols.columns([cols.accessor((r) => r.result ?? "pending", { id: "res", header: "Result" })]) as Col<PfRow & { result?: string | null }>[], ...rowCols.slice(3)];
  return (
    <div className="space-y-5">
      <PageHeader title="Forecast archive" sub="Forecasts recorded before events, locked, and scored after the result. Nothing here is a recommendation." />
      <Notice title="How this works">{d.rules.join(" ")} A model that cannot beat the simple base-rate model, or the market price, is shown as exactly that.</Notice>
      <Panel title="Scorecard" right={<Badge tone={d.chain.intact ? "pos" : "neg"}>{d.chain.intact ? `Record intact (${d.chain.records})` : "Record altered"}</Badge>}>
        {d.models.length === 0 ? <p className="text-sm text-muted">No forecast has been recorded yet.</p> : (
          <div className="overflow-x-auto"><table className="w-full min-w-[640px] text-sm"><thead className="text-left text-xs text-muted"><tr><th className="pb-1 font-medium">Model</th><th className="pb-1 text-right font-medium">Recorded</th><th className="pb-1 text-right font-medium">Scored</th><th className="pb-1 text-right font-medium">Pending</th><th className="pb-1 text-right font-medium">Abstained</th><th className="pb-1 text-right font-medium">Log-loss</th><th className="pb-1 font-medium pl-4">Verdict</th></tr></thead>
            <tbody>{d.models.map((m) => <tr key={m.model} className="border-t border-line align-top"><td className="py-2">{m.model}<span className="block text-xs text-muted">{m.version}</span></td><td className="num py-2 text-right">{m.recorded}</td><td className="num py-2 text-right">{m.scored}</td><td className="num py-2 text-right">{m.pending}</td><td className="num py-2 text-right">{m.abstained}</td><td className="num py-2 text-right">{m.log_loss ?? "–"}</td>
              <td className="py-2 pl-4 text-xs">{m.verdict}{m.vs_base_rate && <span className="num block text-muted">vs base rate {m.vs_base_rate.mean_log_loss_diff > 0 ? "+" : ""}{m.vs_base_rate.mean_log_loss_diff} ({m.vs_base_rate.ci95[0]} to {m.vs_base_rate.ci95[1]}), n={m.vs_base_rate.n}</span>}{m.vs_market && <span className="num block text-muted">vs market {m.vs_market.mean_log_loss_diff > 0 ? "+" : ""}{m.vs_market.mean_log_loss_diff} ({m.vs_market.ci95[0]} to {m.vs_market.ci95[1]}), n={m.vs_market.n}</span>}</td></tr>)}</tbody></table></div>)}
        <p className="mt-3 text-xs text-muted">Log-loss: lower is better. Differences are model minus comparison, so a positive number means the model was worse.</p>
      </Panel>
      {Object.keys(d.abstention_reasons).length > 0 && <Panel title="Abstentions (recorded, not hidden)"><ul className="space-y-1 text-sm">{Object.entries(d.abstention_reasons).map(([k, v]) => <li key={k}><span className="num">{v}</span> × {k}</li>)}</ul></Panel>}
      <Panel title="Upcoming, already recorded">{d.upcoming.length ? <DataTable data={d.upcoming} columns={rowCols} /> : <p className="text-sm text-muted">Nothing upcoming has been recorded.</p>}</Panel>
      <Panel title="Settled and past">{d.past.length ? <DataTable data={d.past} columns={pastCols} /> : <p className="text-sm text-muted">No recorded forecast has reached its event date yet. Scores will appear here once results are collected.</p>}</Panel>
    </div>
  );
}
