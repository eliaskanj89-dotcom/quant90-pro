import { useQuery } from "@tanstack/react-query";
import { Check, Lock } from "lucide-react";
import { lazy, Suspense, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, label, money, pct, qs, when } from "../lib/api";
import type { Pick, Tracker } from "../lib/api";
import { useSession } from "../lib/session";
import { Badge, Button, Empty, ErrorNote, LinkButton, Loading, Notice, Tabs, cx } from "../ui";
import { Account as AccountPage } from "./member";
import { AuthPage } from "./public";

const EquityChart = lazy(() => import("../ui/Chart"));

type Tone = "pos" | "neg" | "neutral" | "warn";
const OUT: Record<string, [string, Tone]> = {
  win: ["Won", "pos"], half_win: ["Half won", "pos"], loss: ["Lost", "neg"], half_loss: ["Half lost", "neg"], push: ["Push", "neutral"],
  void: ["Void", "neutral"], pending: ["Pending", "warn"], postponed: ["Postponed", "warn"], partial: ["Partly settled", "warn"], review: ["Under review", "warn"], disputed: ["Disputed", "warn"],
};
export function statusOf(p: Pick): { text: string; tone: Tone; key: string } {
  const o = p.settlement?.outcome ?? "pending";
  const key = o !== "pending" ? o : p.status?.status ?? "pending";
  const [text, tone] = OUT[key] ?? OUT.pending;
  const legs = key === "partial" && p.status?.legs_total ? ` ${p.status.legs_final}/${p.status.legs_total}` : "";
  return { text: text + legs, tone, key };
}
const toneText = { pos: "text-pos", neg: "text-neg", neutral: "text-muted", warn: "text-warn" } as const;
const stripe = { pos: "bg-pos", neg: "bg-neg", neutral: "bg-line", warn: "bg-warn/70" } as const;
const market = (m: string) => ({ h2h: "Moneyline", total: "Total", spread: "Spread" } as Record<string, string>)[m] ?? label(m);
const fmtOdds = (n?: number) => (n ? n.toFixed(2) : "–");
const fmtU = (n: number) => `${n >= 0 ? "+" : "−"}${Math.abs(n).toFixed(2)}`;

// ------------------------------------------------------------------ one published entry
export function PlayCard({ p }: { p: Pick }) {
  const nav = useNavigate();
  const { me } = useSession();
  if (p.locked) {
    return (
      <li className="relative overflow-hidden rounded-md border border-line bg-surface">
        <span className="absolute inset-y-0 left-0 w-1 bg-accent" aria-hidden />
        <div className="flex items-center gap-3 py-4 pl-5 pr-4">
          <Lock className="h-4 w-4 shrink-0 text-accent" aria-hidden />
          <div className="min-w-0 flex-1">
            <p className="text-sm font-medium">VIP {p.kind === "parlay" ? "parlay" : "play"} · {label(p.sport)}</p>
            <p className="text-xs text-muted">{p.competition} · published {when(p.published_at)}</p>
          </div>
          <LinkButton to={me ? "/membership" : "/account"} variant="primary">{me ? "Unlock" : "Sign in"}</LinkButton>
        </div>
      </li>
    );
  }
  const st = statusOf(p);
  const net = p.settlement?.net_units;
  return (
    <li className="relative overflow-hidden rounded-md border border-line bg-surface">
      <span className={cx("absolute inset-y-0 left-0 w-1", stripe[st.tone])} aria-hidden />
      <div className="py-4 pl-5 pr-4">
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0">
            <p className="flex flex-wrap items-center gap-x-2 text-xs text-muted">
              <span>{label(p.sport)}</span><span>{p.competition}</span>
              {p.tier === "vip" && <Badge tone="accent">VIP</Badge>}{p.is_demo && <Badge tone="warn">Demo</Badge>}
            </p>
            <h3 className="mt-1 text-[17px] font-semibold leading-snug tracking-tight">{p.title ?? p.event_name}</h3>
            <p className="mt-0.5 text-sm text-muted">{p.event_name}{p.start_time ? ` · ${p.start_time}` : p.event_date ? ` · ${p.event_date}` : ""}</p>
          </div>
          <div className="shrink-0 text-right">
            <p className="num text-2xl font-semibold leading-none tracking-tight">{fmtOdds(p.odds)}</p>
            <p className="num mt-1 text-xs text-muted">{p.units?.toFixed(p.units && p.units % 1 ? 1 : 0)}u stake</p>
          </div>
        </div>
        {p.kind === "parlay" && p.observed?.legs.length ? (
          <ul className="mt-3 space-y-1 border-t border-line pt-3 text-sm">
            {p.observed.legs.map((l, i) => <li key={i} className="flex justify-between gap-3"><span>{l.event_name}<span className="text-muted"> · {market(l.market)} {label(l.selection)}{l.line != null ? ` ${l.line}` : ""}</span></span><span className="num text-muted">{fmtOdds(l.odds)}</span></li>)}
          </ul>
        ) : null}
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
          <span className={cx("inline-flex items-center gap-2 text-sm font-medium", toneText[st.tone])}>{st.text}
            {net != null && st.key !== "void" && <span className="num">{fmtU(net)}u</span>}</span>
          <span className="flex items-center gap-4 text-xs text-muted">
            <span>Published {when(p.published_at)}</span>
            <button className="font-medium text-accent hover:underline" onClick={() => nav(`/plays/${p.id}`)}>{p.rationale ? "Read analysis" : "Details"}</button>
          </span>
        </div>
      </div>
    </li>
  );
}

type PickList = { picks: Pick[]; vip_access: boolean; note: string };
const usePicks = (params: Record<string, string | undefined>) =>
  useQuery({ queryKey: ["plays", params], queryFn: () => api<PickList>(`/api/picks${qs(params)}`) });

const STATUSES = [["", "Any status"], ["pending", "Pending"], ["win", "Won"], ["loss", "Lost"], ["void", "Void"], ["push", "Push"], ["half_win", "Half won"], ["half_loss", "Half lost"], ["postponed", "Postponed"], ["partial", "Partly settled"], ["review", "Under review"], ["disputed", "Disputed"]];
const SPORTS = [["", "All sports"], ["football", "Football"], ["american_football", "American football"], ["basketball", "Basketball"], ["baseball", "Baseball"], ["tennis", "Tennis"], ["motorsport", "Formula 1"]];
const Sel = ({ value, onChange, options, label: l }: { value: string; onChange: (v: string) => void; options: string[][]; label: string }) => (
  <select aria-label={l} value={value} onChange={(e) => onChange(e.target.value)} className="h-9 rounded-md border border-line bg-surface px-2.5 text-sm">{options.map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select>
);

function SummaryStrip({ t }: { t: Tracker }) {
  const o = t.overall;
  const cell = (k: string, v: string, tone?: string) => <div><dt className="text-xs text-muted">{k}</dt><dd className={cx("num mt-0.5 whitespace-nowrap text-base font-semibold sm:text-lg", tone)}>{v}</dd></div>;
  return (
    <dl className="grid grid-cols-4 gap-2 sm:gap-3">
      {cell("Net units", fmtU(o.units_profit), o.units_profit >= 0 ? "text-pos" : "text-neg")}
      {cell("ROI", o.roi == null ? "–" : pct(o.roi, 1))}
      {cell("Record", `${o.wins}-${o.losses}-${o.pushes + o.void}`)}
      {cell("Settled", String(o.settled))}
    </dl>
  );
}

const MIN_SUMMARY = 30;

export function HomePage() {
  const { config } = useSession();
  const t = useQuery({ queryKey: ["tracker"], queryFn: () => api<Tracker>("/api/tracker") });
  const latest = usePicks({ kind: "pick", tier: "free", limit: "4" });
  const vip = config?.plans.find((p) => p.code === "vip");
  const n = t.data?.overall.settled ?? 0;
  return (
    <div className="mx-auto max-w-3xl space-y-12">
      <section className="pt-2">
        <p className="text-sm text-muted">Data. Discipline. Transparency.</p>
        <h1 className="mt-3 max-w-2xl text-[2rem] font-semibold leading-[1.15] tracking-tight sm:text-4xl">A sports research feed with a record you can check.</h1>
        <p className="mt-4 max-w-xl text-base leading-7 text-muted">QUANT90 publishes plays with the odds recorded at the time, a stake in hypothetical units and a written method. Every play is settled automatically from the official result. Losses stay on the record.</p>
        <div className="mt-6 flex flex-wrap gap-3"><LinkButton to="/plays" variant="primary">Today's plays</LinkButton><LinkButton to="/results">See the results</LinkButton></div>
      </section>

      <section aria-labelledby="latest">
        <div className="mb-3 flex items-baseline justify-between"><h2 id="latest" className="text-lg font-semibold">Latest public plays</h2><Link to="/plays" className="text-sm text-muted underline hover:text-ink">All plays</Link></div>
        {latest.isLoading ? <Loading rows={2} /> : latest.data!.picks.filter((p) => !p.locked).length === 0 ? <Empty>No public plays are live. We publish only when the research supports it.</Empty> :
          <ul className="space-y-3">{latest.data!.picks.filter((p) => !p.locked).slice(0, 3).map((p) => <PlayCard key={p.id} p={p} />)}</ul>}
      </section>

      <section aria-labelledby="perf">
        <h2 id="perf" className="mb-3 text-lg font-semibold">Verified performance</h2>
        <div className="rounded-md border border-line bg-surface p-4">
          {t.data && n >= MIN_SUMMARY ? <><SummaryStrip t={t.data} /><p className="mt-3 text-xs text-muted">{t.data.includes_demo ? "Demo entries, not a real record. " : ""}All settled plays, losses included. <Link className="underline" to="/results">Full results</Link></p></>
            : <p className="text-sm text-muted">The record is summarised here once {MIN_SUMMARY} plays have settled. {n} so far. Until then, every play is still listed on the <Link className="underline" to="/results">results page</Link>.</p>}
        </div>
      </section>

      <section aria-labelledby="plans" className="grid gap-4 sm:grid-cols-2">
        <h2 id="plans" className="sr-only">Membership</h2>
        {[["Free", "$0", "Public plays, the full results record and methodology."], ["VIP", vip ? money(vip.price_cents, vip.currency) : "–", "Every play, parlays and full analysis. Not on sale yet."]].map(([n2, pr, d]) => (
          <div key={n2} className="rounded-md border border-line bg-surface p-4"><p className="text-sm font-semibold">{n2}</p><p className="num mt-1 text-2xl font-semibold">{pr}<span className="font-sans text-sm font-normal text-muted"> /month</span></p><p className="mt-2 text-sm text-muted">{d}</p></div>))}
      </section>

      <section aria-labelledby="how">
        <h2 id="how" className="mb-3 text-lg font-semibold">How it works</h2>
        <ul className="space-y-2 text-sm leading-6 text-muted">
          <li>Plays come from documented statistical research and are approved by a person before publication.</li>
          <li>Odds and units are recorded at publication and never edited. A correction is a new record with a reason.</li>
          <li>The bookmaker's closing price has beaten our baseline models in our tests. We publish that too. <Link className="underline" to="/methodology">Methodology</Link></li>
        </ul>
      </section>

      <section aria-labelledby="faq"><h2 id="faq" className="mb-3 text-lg font-semibold">Common questions</h2><FaqList short /></section>
      <Notice title="Responsible gambling">QUANT90 does not take bets or hold funds. Nothing here is a promise of profit. 18+ only. <Link className="underline" to="/responsible-gambling">Get help and set limits</Link></Notice>
    </div>
  );
}

export function PlaysPage() {
  const [f, setF] = useState({ sport: "", date: "", status: "", tier: "" });
  const set = (k: string) => (v: string) => setF((s) => ({ ...s, [k]: v }));
  const params = { kind: "pick", scope: f.date || f.status ? undefined : "today", sport: f.sport || undefined, date_from: f.date || undefined, date_to: f.date || undefined, status: f.status || undefined, tier: f.tier || undefined };
  const q = usePicks(params);
  const filtered = !!(f.sport || f.date || f.status || f.tier);
  return (
    <div className="mx-auto max-w-2xl space-y-5">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight">Today's plays</h1>
        <p className="mt-1 text-sm text-muted">In order of publication, newest first. Open plays and anything published or played today.</p>
      </header>
      <div className="flex flex-wrap gap-2">
        <Sel label="Sport" value={f.sport} onChange={set("sport")} options={SPORTS} />
        <Sel label="Status" value={f.status} onChange={set("status")} options={STATUSES} />
        <Sel label="Access" value={f.tier} onChange={set("tier")} options={[["", "Free and VIP"], ["free", "Free"], ["vip", "VIP"]]} />
        <input type="date" aria-label="Published on" value={f.date} onChange={(e) => set("date")(e.target.value)} className="h-9 rounded-md border border-line bg-surface px-2.5 text-sm" />
        {filtered && <Button variant="ghost" onClick={() => setF({ sport: "", date: "", status: "", tier: "" })}>Clear</Button>}
      </div>
      {q.isLoading ? <Loading /> : q.error ? <ErrorNote error={q.error} /> :
        q.data!.picks.length === 0 ? <Empty>{filtered ? "No plays match these filters." : "No plays are published right now. We only publish when the research supports it, so some days are empty."}</Empty> :
          <ul className="space-y-3">{q.data!.picks.map((p) => <PlayCard key={p.id} p={p} />)}</ul>}
    </div>
  );
}

export function ParlaysPage() {
  const q = usePicks({ kind: "parlay" });
  return (
    <div className="mx-auto max-w-2xl space-y-5">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight">Parlays</h1>
        <p className="mt-1 text-sm text-muted">Combined selections: every leg must land. Combining outcomes does not make them safer, and the bookmaker margin compounds, so parlays are tracked separately from singles.</p>
      </header>
      {q.isLoading ? <Loading /> : q.error ? <ErrorNote error={q.error} /> :
        q.data!.picks.length === 0 ? <Empty>No parlays published yet.</Empty> :
          <ul className="space-y-3">{q.data!.picks.map((p) => <PlayCard key={p.id} p={p} />)}</ul>}
    </div>
  );
}

const RANGES = [["today", "Today"], ["yesterday", "Yesterday"], ["week", "This week"], ["last_week", "Last week"], ["month", "This month"], ["last_month", "Last month"], ["year", "This year"], ["all", "All time"], ["custom", "Custom"]];

export function ResultsPage() {
  const [range, setRange] = useState("all");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [basis, setBasis] = useState("event");
  const [period, setPeriod] = useState("weekly");
  const [shown, setShown] = useState(10);
  const [sport, setSport] = useState("");
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [tierSel, setTierSel] = useState("");
  const t = useQuery({ queryKey: ["tracker", range, from, to, basis, sport, tierSel], queryFn: () => api<Tracker>(`/api/tracker${qs({ range, date_from: range === "custom" ? from : undefined, date_to: range === "custom" ? to : undefined, basis, sport, tier: tierSel })}`) });
  const list = useQuery({ queryKey: ["results", sport, status, search, tierSel], queryFn: () => api<PickList>(`/api/picks${qs({ sport, status, q: search, tier: tierSel, limit: 300 })}`) });
  if (t.isLoading && !t.data) return <Loading />;
  if (t.error) return <ErrorNote error={t.error} />;
  const d = t.data!, o = d.overall;
  const stat = (k: string, v: string, tone?: string, hint?: string) => <div><dt className="text-xs text-muted">{k}</dt><dd className={cx("num mt-1 text-xl font-semibold tracking-tight sm:text-2xl", tone)}>{v}</dd>{hint && <p className="num text-xs text-muted">{hint}</p>}</div>;
  const rows = period === "all" ? [] : d.periods[period as "daily"].slice(-14).reverse();
  const empty = o.settled === 0;
  return (
    <div className="mx-auto max-w-3xl space-y-8">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight">Results</h1>
        <p className="mt-1 text-sm text-muted">{d.basis}</p>
      </header>
      {d.includes_demo && <Notice tone="warn" title="Demo data">These figures come from flagged demonstration entries, not real plays.</Notice>}
      <div className="flex flex-wrap items-center gap-2">
        <Sel label="Period" value={range} onChange={setRange} options={RANGES} />
        {range === "custom" && <><input type="date" aria-label="From" value={from} onChange={(e) => setFrom(e.target.value)} className="h-9 rounded-md border border-line bg-surface px-2.5 text-sm" /><input type="date" aria-label="To" value={to} onChange={(e) => setTo(e.target.value)} className="h-9 rounded-md border border-line bg-surface px-2.5 text-sm" /></>}
        <Sel label="Date basis" value={basis} onChange={setBasis} options={[["event", "By event date"], ["published", "By publication date"], ["settled", "By settlement date"]]} />
        <Sel label="Sport" value={sport} onChange={setSport} options={SPORTS} />
        <Sel label="Access" value={tierSel} onChange={setTierSel} options={[["", "Free and VIP"], ["free", "Free only"], ["vip", "VIP only"]]} />
      </div>
      {empty ? <Empty>Nothing has settled in this selection.{o.pending ? ` ${o.pending} pending.` : ""}</Empty> : (
        <dl className="grid grid-cols-2 gap-x-6 gap-y-5 rounded-md border border-line bg-surface p-5 sm:grid-cols-4">
          {stat("Net units", fmtU(o.units_profit), o.units_profit >= 0 ? "text-pos" : "text-neg", `${fmtU(o.gross_profit_units)} / ${fmtU(o.gross_loss_units)}`)}
          {stat("ROI (yield)", o.roi == null ? "–" : pct(o.roi, 1), undefined, `on ${o.settled_units.toFixed(1)}u settled`)}
          {stat("Win rate", o.win_rate == null ? "–" : pct(o.win_rate, 0), undefined, `${o.won + o.half_won} won, ${o.lost + o.half_lost} lost`)}
          {stat("Max drawdown", `−${o.max_drawdown_units.toFixed(2)}u`, "text-neg", `longest losing run ${o.longest_losing_streak}`)}
          {stat("Settled", String(o.settled), undefined, `of ${o.published} published`)}
          {stat("Void / push", String(o.void + o.pushes))}
          {stat("Average odds", o.average_odds ? o.average_odds.toFixed(2) : "–")}
          {stat("Pending", String(o.pending), undefined, `${o.pending_units.toFixed(1)}u, not in the figures`)}
        </dl>
      )}
      <Notice tone={d.validation.edge_claim_permitted ? "info" : "warn"} title={`${d.validation.settled} settled plays. ${d.validation.min_settled_for_any_claim} are needed before we say anything about an edge.`}>{d.validation.statement}</Notice>

      <section aria-labelledby="cum">
        <h2 id="cum" className="mb-2 text-base font-semibold">Cumulative units</h2>
        {d.equity_curve.length ? <div className="rounded-md border border-line bg-surface p-3"><Suspense fallback={<Loading rows={3} />}><EquityChart points={d.equity_curve} height={240} /></Suspense></div> : <Empty>No settled plays in this selection.</Empty>}
      </section>

      <section aria-labelledby="per">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2"><h2 id="per" className="text-base font-semibold">By period</h2><Tabs tabs={PERIODS.slice(0, 3)} value={period} onChange={setPeriod} /></div>
        {rows.length === 0 ? <Empty>Nothing settled yet.</Empty> :
          <div className="overflow-x-auto rounded-md border border-line bg-surface"><table className="w-full text-sm"><thead className="text-left text-xs text-muted"><tr><th className="px-3 py-2 font-medium">{period === "weekly" ? "Week of" : period === "daily" ? "Day" : "Month"}</th><th className="px-3 py-2 font-medium">W-L</th><th className="px-3 py-2 text-right font-medium">Units</th><th className="px-3 py-2 text-right font-medium">ROI</th></tr></thead>
            <tbody>{rows.map((r) => <tr key={r.period} className="border-t border-line"><td className="num px-3 py-2">{r.period}</td><td className="num px-3 py-2">{r.won}-{r.lost}</td><td className={cx("num px-3 py-2 text-right", r.units >= 0 ? "text-pos" : "text-neg")}>{fmtU(r.units)}</td><td className="num px-3 py-2 text-right">{r.roi == null ? "–" : pct(r.roi, 0)}</td></tr>)}</tbody></table></div>}
        <p className="mt-2 text-xs text-muted">Losing periods are shown the same way as winning ones.</p>
      </section>

      <div className="grid gap-8 md:grid-cols-2">
        <section><h2 className="mb-2 text-base font-semibold">Singles and combined</h2><Breakdown rows={Object.entries(d.by_kind).map(([k, v]) => [k === "single" ? "Singles" : "Combined", v])} /></section>
        <section><h2 className="mb-2 text-base font-semibold">Free and VIP</h2><Breakdown rows={Object.entries(d.by_tier).map(([k, v]) => [k === "vip" ? "VIP" : "Free", v])} /></section>
      </div>
      <section><h2 className="mb-2 text-base font-semibold">By sport</h2><Breakdown rows={Object.entries(d.by_sport).filter(([, v]) => v.settled > 0).map(([k, v]) => [label(k), v])} /></section>

      <section aria-labelledby="hist">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2"><h2 id="hist" className="text-base font-semibold">Publication archive</h2>
          <a className="text-sm text-muted underline hover:text-ink" href="/api/export.csv" download>Download CSV</a></div>
        <div className="mb-3 flex flex-wrap gap-2">
          <input type="search" aria-label="Search the archive" placeholder="Search event, play or league" value={search} onChange={(e) => { setSearch(e.target.value); setShown(10); }} className="h-9 min-w-0 flex-1 rounded-md border border-line bg-surface px-3 text-sm" />
          <Sel label="Status" value={status} onChange={(v) => { setStatus(v); setShown(10); }} options={STATUSES} />
        </div>
        {list.isLoading ? <Loading /> : list.error ? <ErrorNote error={list.error} /> : list.data!.picks.length === 0 ? <Empty>No plays match.</Empty> :
          <><ul className="space-y-3">{list.data!.picks.slice(0, shown).map((p) => <PlayCard key={p.id} p={p} />)}</ul>
            {shown < list.data!.picks.length && <Button className="mt-3 w-full" onClick={() => setShown(shown + 20)}>Show more ({list.data!.picks.length - shown} left)</Button>}</>}
      </section>
      <p className="text-xs text-muted">Losing and void plays are never removed and published odds are never edited. A correction is a new settlement record with a reason in the audit log. <Link className="text-ink underline" to="/how-we-count">How we count</Link></p>
    </div>
  );
}

function Breakdown({ rows }: { rows: [string, Tracker["overall"]][] }) {
  return (
    <div className="overflow-x-auto rounded-md border border-line bg-surface"><table className="w-full text-sm"><thead className="text-left text-xs text-muted"><tr><th className="px-3 py-2 font-medium"> </th><th className="px-3 py-2 font-medium">Settled</th><th className="px-3 py-2 font-medium">W-L</th><th className="px-3 py-2 text-right font-medium">Units</th><th className="px-3 py-2 text-right font-medium">ROI</th></tr></thead>
      <tbody>{rows.map(([k, v]) => <tr key={k} className="border-t border-line"><td className="px-3 py-2 font-medium">{k}</td><td className="num px-3 py-2">{v.settled}</td><td className="num px-3 py-2">{v.won + v.half_won}-{v.lost + v.half_lost}</td><td className={cx("num px-3 py-2 text-right", v.units_profit >= 0 ? "text-pos" : "text-neg")}>{fmtU(v.units_profit)}</td><td className="num px-3 py-2 text-right">{v.roi == null ? "–" : pct(v.roi, 0)}</td></tr>)}</tbody></table></div>
  );
}

export function MembershipPage() {
  const { config, me } = useSession();
  const vip = config?.plans.find((p) => p.code === "vip");
  const open = !!(config?.payments_enabled && config.paid_content_enabled);
  const free = ["Free plays", "Full results and performance record", "Cumulative units, drawdown and period breakdowns"];
  const paid = ["Every play, including VIP", "Parlays and full analysis", "Notifications when plays are published"];
  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <header><h1 className="text-2xl font-semibold tracking-tight">Membership</h1><p className="mt-1 text-sm text-muted">The record is public on both plans. VIP adds the plays.</p></header>
      {!open && <Notice tone="warn" title="VIP is not on sale yet">Payments are switched off until payment and legal reviews are finished. You can join free now.</Notice>}
      <div className="grid gap-4 md:grid-cols-2">
        {[{ n: "Free", price: "$0", feat: free, vip: false }, { n: "VIP", price: vip ? money(vip.price_cents, vip.currency) : "–", feat: [...free.slice(0, 1), ...paid], vip: true }].map((c) => (
          <section key={c.n} className={cx("rounded-md border bg-surface p-5", c.vip ? "border-accent" : "border-line")}>
            <h2 className="text-sm font-semibold">{c.n}</h2>
            <p className="num mt-1 text-3xl font-semibold tracking-tight">{c.price}<span className="text-sm font-normal text-muted"> /month</span></p>
            <ul className="mt-4 space-y-2 text-sm">{c.feat.map((f) => <li key={f} className="flex gap-2"><Check className="mt-0.5 h-4 w-4 shrink-0 text-pos" aria-hidden />{f}</li>)}</ul>
            <div className="mt-5">{c.vip ? <Button disabled={!open} className="w-full">{open ? "Upgrade to VIP" : "VIP not available yet"}</Button> : <LinkButton to="/account" variant="primary" className="w-full">{me ? "Your account" : "Join free"}</LinkButton>}</div>
          </section>))}
      </div>
      <p className="text-sm text-muted">Membership pays for access to published analysis. It is not a promise of results. 18+ only. We never take bets or hold your money. <Link className="text-accent underline" to="/how-we-count">How we count results</Link></p>
    </div>
  );
}

export function AccountRoute({ mode }: { mode?: "login" | "register" }) {
  const { me, loading } = useSession();
  if (loading) return null;
  return me ? <AccountPage /> : <AuthPage mode={mode ?? "login"} />;
}

export const HowWeCount = () => (
  <article className="mx-auto max-w-2xl space-y-4 text-[15px] leading-7">
    <h1 className="text-2xl font-semibold tracking-tight">How we count</h1>
    <ul className="list-disc space-y-2 pl-5">
      <li><b>Units.</b> Each play has a hypothetical stake in units. Profit on a win is stake × (odds − 1). A loss is −stake. Half won pays half the win, half lost loses half the stake. Push and void return the stake.</li>
      <li><b>Odds.</b> The odds are the ones we recorded at publication and are never changed afterwards.</li>
      <li><b>Net units</b> are the sum of profit over settled plays. <b>Settled units</b> are the stakes of settled plays, voids excluded. <b>ROI</b> is net units divided by settled units.</li>
      <li><b>Win rate</b> is (won + half of half-won) divided by (won + lost + half-won + half-lost). Pushes and voids are left out.</li>
      <li><b>Parlays.</b> The odds are the product of the leg odds. A lost leg loses the parlay straight away. Void and push legs drop out at 1.00. Until every leg is final, the parlay shows as partly settled.</li>
      <li><b>Periods</b> use the event date in UTC. Weeks start on Monday.</li>
      <li><b>Max drawdown</b> is the biggest fall from a peak of the cumulative-units line, in publication order.</li>
      <li><b>Settlement</b> is automatic from authorised final results. Postponed events stay open. If the data is missing or unreliable the play goes to manual review, we never guess.</li>
      <li><b>Corrections</b> are new records with a written reason; the original stays visible in the audit trail.</li>
    </ul>
    <p className="text-muted">Results are hypothetical and do not predict future results. This is information, not betting advice.</p>
  </article>
);

const PERIODS = [{ value: "daily", label: "Daily" }, { value: "weekly", label: "Weekly" }, { value: "monthly", label: "Monthly" }];

const FAQS: [string, string][] = [
  ["Do you take bets or hold money?", "No. QUANT90 publishes research only. We never take wagers, hold betting funds or connect to bookmaker accounts."],
  ["Are the plays guaranteed?", "No. Nothing is guaranteed and results vary. Past results do not predict future results."],
  ["What do units mean?", "Units are an accounting device for the record. A 1u play that wins at odds of 2.00 is +1.00u. They are not advice on how much to stake."],
  ["How are plays settled?", "Automatically from authorised final results. If the data is missing, conflicting or unreliable the play goes to manual review. We never guess."],
  ["Can you change or delete a result?", "No. Published odds, units and plays are permanent. A correction is a new record with a reason and an audit entry."],
  ["Is there a profitable edge?", "Not proven. In our tests the bookmaker's closing price has beaten our baseline models. We will not claim an edge without a large settled sample and independent validation."],
  ["When does VIP open?", "Paid membership stays closed until data rights, payment and legal checks are complete."],
];
export function FaqList({ short }: { short?: boolean }) {
  return <div className="divide-y divide-line rounded-md border border-line bg-surface">{(short ? FAQS.slice(0, 4) : FAQS).map(([q, a]) => <details key={q} className="px-4 py-3"><summary className="cursor-pointer text-sm font-medium">{q}</summary><p className="mt-2 text-sm leading-6 text-muted">{a}</p></details>)}{short && <p className="px-4 py-3 text-sm"><Link className="underline" to="/faq">All questions</Link></p>}</div>;
}
export const FaqPage = () => <div className="mx-auto max-w-2xl space-y-4"><h1 className="text-2xl font-semibold tracking-tight">Questions</h1><FaqList /></div>;

const Prose = ({ children }: { children: React.ReactNode }) => <article className="mx-auto max-w-2xl space-y-4 text-[15px] leading-7 [&_h1]:text-2xl [&_h1]:font-semibold [&_h1]:tracking-tight [&_h2]:mt-8 [&_h2]:text-base [&_h2]:font-semibold [&_li]:ml-5 [&_li]:list-disc [&_a]:underline">{children}</article>;

export const AboutPage = () => (
  <Prose><h1>About QUANT90</h1>
    <p>QUANT90 replaces the Telegram channel with a website. Plays are published in order, each with the odds and units recorded at the time, and a results page counts every one of them.</p>
    <p>Behind the feed is a private research system: collected sports data, statistical models, tests against bookmaker prices and a log of forecasts recorded before events. It is not a public stats site, a sportsbook or an exchange.</p>
    <h2>What we do not do</h2>
    <ul><li>We do not take bets, hold funds or run automated real-money wagering.</li><li>We do not invent results, testimonials or customer numbers.</li><li>We do not delete losing plays or change published odds.</li></ul>
    <p className="text-muted">Demo content, where shown, is labelled and never counted as a record.</p></Prose>
);

export const MethodologyPage = () => (
  <Prose><h1>Methodology</h1>
    <h2>Research</h2><p>Sport-specific models estimate probabilities from historical data, using only information available before each event. Models are tested on later periods, never on the data they were fitted to, and compared with the bookmaker's closing price with the margin removed.</p>
    <h2>What we have found</h2><p>So far the closing price has been more accurate than our baseline models in football and the NFL. We have found no proven edge. Disagreeing with a bookmaker is not evidence that we are right.</p>
    <h2>Prospective testing</h2><p>Forecasts are recorded before events start, including the ones we skip, then scored after settlement. The preregistered bar for any edge claim is at least 1,000 scored events with the full 95% interval better than the market.</p>
    <h2>Publication</h2><p>A person reviews and approves every play. We publish nothing to fill a quota, and a play only goes out if its data sources are cleared for commercial use.</p>
    <h2>Settlement and counting</h2><p>Results come from authorised sources and settle automatically under written rules. Uncertain cases go to manual review. See <Link to="/how-we-count">how we count</Link>.</p>
    <h2>Limits</h2><p>Historical findings may not hold in current markets. Small samples are noisy and can show profit or loss by chance.</p></Prose>
);

export const ContactPage = () => (
  <Prose><h1>Contact</h1>
    <p>A support address will be published here before launch. Until then, members can reach us through their account once paid membership opens.</p>
    <p className="text-muted">We do not give betting advice by message and will never ask for your passwords or payment details.</p></Prose>
);
