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
import { FilterBar } from "./views";

const EquityChart = lazy(() => import("../ui/Chart"));

type Tone = "pos" | "neg" | "neutral" | "warn";
const OUT: Record<string, [string, Tone]> = {
  win: ["Won", "pos"], half_win: ["Half won", "pos"], loss: ["Lost", "neg"], half_loss: ["Half lost", "neg"], push: ["Push", "neutral"],
  void: ["Void", "neutral"], pending: ["Pending", "warn"], postponed: ["Postponed", "warn"], partial: ["Partly settled", "warn"], review: ["Under review", "warn"],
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

function RecordStrip() {
  const t = useQuery({ queryKey: ["tracker"], queryFn: () => api<Tracker>("/api/tracker") });
  const o = t.data?.overall;
  if (!o || o.published === 0) return null;
  const cell = (k: string, v: string, tone?: string) => <div><dt className="text-xs text-muted">{k}</dt><dd className={cx("num mt-0.5 whitespace-nowrap text-base font-semibold sm:text-lg", tone)}>{v}</dd></div>;
  return (
    <Link to="/results" className="block rounded-md border border-line bg-surface px-4 py-3 hover:border-muted" aria-label="Open results">
      <dl className="grid grid-cols-4 gap-2 sm:gap-3">
        {cell("Net units", fmtU(o.units_profit), o.units_profit >= 0 ? "text-pos" : "text-neg")}
        {cell("ROI", o.roi == null ? "–" : pct(o.roi, 1))}
        {cell("Record", `${o.wins}-${o.losses}-${o.pushes + o.void}`)}
        {cell("Settled", String(o.settled))}
      </dl>
      <p className="mt-2 text-xs text-muted">All published plays, losses included. Hypothetical units, not real wagers.</p>
    </Link>
  );
}

// ------------------------------------------------------------------ pages
export function TodayPage() {
  const { me, config } = useSession();
  const q = usePicks({ kind: "pick", scope: "today" });
  const vipLocked = q.data?.picks.some((p) => p.locked);
  return (
    <div className="mx-auto max-w-2xl space-y-5">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight">Today's plays</h1>
        <p className="mt-1 text-sm text-muted">Every play is published before the event with the odds we saw, then settled automatically from the final result.</p>
      </header>
      {!me && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-md bg-ink px-4 py-3 text-bg">
          <p className="text-sm">Free plays are open to everyone. Create a free account to follow the record.</p>
          <LinkButton to="/account" variant="primary">Join free</LinkButton>
        </div>
      )}
      <RecordStrip />
      {q.isLoading ? <Loading /> : q.error ? <ErrorNote error={q.error} /> :
        q.data!.picks.length === 0 ? <Empty>No plays are published right now. We only publish when the research supports it, so some days are empty. Check Results for the full record.</Empty> :
          <ul className="space-y-3">{q.data!.picks.map((p) => <PlayCard key={p.id} p={p} />)}</ul>}
      {vipLocked && !config?.paid_content_enabled && <Notice title="VIP is not open yet">Paid membership launches after payment and legal checks are complete.</Notice>}
    </div>
  );
}

export function ParlaysPage() {
  const q = usePicks({ kind: "parlay" });
  return (
    <div className="mx-auto max-w-2xl space-y-5">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight">Parlays</h1>
        <p className="mt-1 text-sm text-muted">Combined selections. Every leg must land, and the bookmaker margin compounds, so parlays are tracked separately from singles.</p>
      </header>
      {q.isLoading ? <Loading /> : q.error ? <ErrorNote error={q.error} /> :
        q.data!.picks.length === 0 ? <Empty>No parlays published yet.</Empty> :
          <ul className="space-y-3">{q.data!.picks.map((p) => <PlayCard key={p.id} p={p} />)}</ul>}
    </div>
  );
}

const PERIODS = [{ value: "daily", label: "Daily" }, { value: "weekly", label: "Weekly" }, { value: "monthly", label: "Monthly" }, { value: "all", label: "All time" }];

export function ResultsPage() {
  const [sport, setSport] = useState("");
  const [competition, setCompetition] = useState("");
  const [period, setPeriod] = useState("weekly");
  const [shown, setShown] = useState(10);
  const t = useQuery({ queryKey: ["tracker"], queryFn: () => api<Tracker>("/api/tracker") });
  const list = useQuery({ queryKey: ["results", sport, competition], queryFn: () => api<PickList>(`/api/results${qs({ sport, competition, limit: 60 })}`) });
  if (t.isLoading) return <Loading />;
  if (t.error) return <ErrorNote error={t.error} />;
  const d = t.data!, o = d.overall;
  const stat = (k: string, v: string, tone?: string, hint?: string) => <div><dt className="text-xs text-muted">{k}</dt><dd className={cx("num mt-1 text-2xl font-semibold tracking-tight", tone)}>{v}</dd>{hint && <p className="num text-xs text-muted">{hint}</p>}</div>;
  const rows = period === "all" ? [] : d.periods[period as "daily"].slice(-14).reverse();
  return (
    <div className="mx-auto max-w-3xl space-y-8">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight">Results</h1>
        <p className="mt-1 text-sm text-muted">{d.basis}</p>
      </header>
      {d.includes_demo && <Notice tone="warn" title="Demo data">These figures come from flagged demonstration entries, not real plays.</Notice>}
      <dl className="grid grid-cols-2 gap-x-6 gap-y-5 rounded-md border border-line bg-surface p-5 sm:grid-cols-4">
        {stat("Net units", fmtU(o.units_profit), o.units_profit >= 0 ? "text-pos" : "text-neg")}
        {stat("ROI", o.roi == null ? "–" : pct(o.roi, 1), undefined, `on ${o.settled_units.toFixed(1)}u settled`)}
        {stat("Win rate", o.win_rate == null ? "–" : pct(o.win_rate, 0), undefined, `${o.won + o.half_won} won, ${o.lost + o.half_lost} lost`)}
        {stat("Max drawdown", `−${o.max_drawdown_units.toFixed(2)}u`)}
        {stat("Won", String(o.won + o.half_won))}{stat("Lost", String(o.lost + o.half_lost))}{stat("Void / push", String(o.void + o.pushes))}{stat("Pending", String(o.pending))}
      </dl>
      <Notice tone={d.validation.edge_claim_permitted ? "info" : "warn"} title={`${d.validation.settled} settled plays. ${d.validation.min_settled_for_any_claim} are needed before we say anything about an edge.`}>{d.validation.statement}</Notice>

      <section aria-labelledby="cum">
        <h2 id="cum" className="mb-2 text-base font-semibold">Cumulative units</h2>
        {d.equity_curve.length ? <div className="rounded-md border border-line bg-surface p-3"><Suspense fallback={<Loading rows={3} />}><EquityChart points={d.equity_curve} height={240} /></Suspense></div> : <Empty>No settled plays yet.</Empty>}
      </section>

      <section aria-labelledby="per">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2"><h2 id="per" className="text-base font-semibold">Performance by period</h2><Tabs tabs={PERIODS} value={period} onChange={setPeriod} /></div>
        {period === "all" ? <Breakdown rows={[["All time", o]]} /> : rows.length === 0 ? <Empty>Nothing settled yet.</Empty> :
          <div className="overflow-x-auto rounded-md border border-line bg-surface"><table className="w-full text-sm"><thead className="text-left text-xs text-muted"><tr><th className="px-3 py-2 font-medium">{period === "weekly" ? "Week of" : label(period).replace("ly", "")}</th><th className="px-3 py-2 font-medium">W-L</th><th className="px-3 py-2 text-right font-medium">Units</th><th className="px-3 py-2 text-right font-medium">ROI</th></tr></thead>
            <tbody>{rows.map((r) => <tr key={r.period} className="border-t border-line"><td className="num px-3 py-2">{r.period}</td><td className="num px-3 py-2">{r.won}-{r.lost}</td><td className={cx("num px-3 py-2 text-right", r.units >= 0 ? "text-pos" : "text-neg")}>{fmtU(r.units)}</td><td className="num px-3 py-2 text-right">{r.roi == null ? "–" : pct(r.roi, 0)}</td></tr>)}</tbody></table></div>}
      </section>

      <div className="grid gap-8 md:grid-cols-2">
        <section><h2 className="mb-2 text-base font-semibold">Singles and parlays</h2><Breakdown rows={Object.entries(d.by_kind).map(([k, v]) => [k === "single" ? "Singles" : "Parlays", v])} /></section>
        <section><h2 className="mb-2 text-base font-semibold">By sport</h2><Breakdown rows={Object.entries(d.by_sport).filter(([, v]) => v.published > 0 && v.settled > 0).map(([k, v]) => [label(k), v])} /></section>
      </div>

      <section aria-labelledby="hist">
        <h2 id="hist" className="mb-2 text-base font-semibold">Every settled play</h2>
        <FilterBar sport={sport} setSport={setSport} competition={competition} setCompetition={setCompetition} />
        {list.isLoading ? <Loading /> : list.error ? <ErrorNote error={list.error} /> : list.data!.picks.length === 0 ? <Empty>No settled plays match.</Empty> :
          <><ul className="space-y-3">{list.data!.picks.slice(0, shown).map((p) => <PlayCard key={p.id} p={p} />)}</ul>
            {shown < list.data!.picks.length && <Button className="mt-3 w-full" onClick={() => setShown(shown + 20)}>Show more ({list.data!.picks.length - shown} left)</Button>}</>}
      </section>
      <p className="text-xs text-muted">Losing and void plays are never removed and published odds are never edited. A correction is a new settlement record with a reason in the audit log. <Link className="text-accent underline" to="/how-we-count">How we count</Link></p>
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
