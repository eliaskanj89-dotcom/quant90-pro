import { useQuery } from "@tanstack/react-query";
import { Check, X } from "lucide-react";
import { useState } from "react";
import type { ReactNode } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { api, ApiError, money } from "../lib/api";
import type { Me, SportEvent, Tracker } from "../lib/api";
import { useSession } from "../lib/session";
import { Badge, Button, Field, Input, LinkButton, NativeSelect, Notice, PageHeader, Panel, Stat } from "../ui";
import { EventCenter } from "./centre";
import { GoLink, PicksView, TrackerView, today } from "./views";

export function Home() {
  const t = useQuery({ queryKey: ["tracker"], queryFn: () => api<Tracker>("/api/tracker") });
  const ev = useQuery({ queryKey: ["home-events"], queryFn: () => api<{ events: SportEvent[]; count: number }>(`/api/events?day=${today()}&limit=6`) });
  const o = t.data?.overall;
  return (
    <div className="space-y-14">
      <section className="grid items-center gap-8 pt-4 md:grid-cols-[1.2fr_1fr]">
        <div>
          <p className="text-sm font-medium text-accent">Data over instinct.</p>
          <h1 className="mt-2 text-4xl font-semibold leading-tight tracking-tight md:text-5xl">Sports research you can check.</h1>
          <p className="mt-4 max-w-xl text-lg text-muted">QUANT90 collects public sports data, estimates probabilities with documented statistical models and publishes every selection with its price, its reasoning and its result. Winners and losers stay on the record.</p>
          <div className="mt-6 flex flex-wrap gap-3"><LinkButton to="/register" variant="primary">Create a free account</LinkButton><LinkButton to="/track-record">See the track record</LinkButton></div>
        </div>
        <Panel title="Record so far" right={<Link to="/track-record" className="text-xs text-accent hover:underline">Full tracker</Link>}>
          {!o ? <p className="text-sm text-muted">Loading…</p> : o.published === 0 ? <p className="text-sm text-muted">No selections have been published yet. When they are, every one will be listed here, win or lose.</p> :
            <dl className="grid grid-cols-2 gap-4"><Stat label="Published" value={o.published} /><Stat label="Settled" value={o.settled} /><Stat label="Units" value={`${o.units_profit >= 0 ? "+" : ""}${o.units_profit.toFixed(2)}`} hint="1 unit each" /><Stat label="Max drawdown" value={`${o.max_drawdown_units.toFixed(2)}u`} /></dl>}
          <p className="mt-4 border-t border-line pt-3 text-xs text-muted">{t.data?.validation.statement}</p>
        </Panel>
      </section>

      <section className="grid gap-px overflow-hidden rounded-md border border-line bg-line md:grid-cols-3">
        {[["What you get", "Daily fixtures, scores and statistics across football, NFL, F1, tennis, cricket and chess, collected automatically from licensed or openly published sources. VIP adds full research, market prices and the complete history."],
          ["How the research works", "Models are fitted only on past data, tested on later seasons, and compared with the bookmaker's own closing price. In our tests so far the closing price has been more accurate than our models, and the methodology page says so."],
          ["How performance is measured", "Every published selection is stored permanently with the odds we saw at the time. We settle it from the official result, include the losers, and show sample size and drawdown. Corrections are logged, never hidden."]].map(([h, p]) => (
          <div key={h} className="bg-surface p-5"><h2 className="font-semibold">{h}</h2><p className="mt-2 text-sm text-muted">{p}</p></div>))}
      </section>

      <section>
        <div className="mb-3 flex items-end justify-between"><h2 className="text-xl font-semibold">Today's events</h2><GoLink to="/events">All events</GoLink></div>
        {ev.data?.events.length ? <ul className="divide-y divide-line rounded-md border border-line bg-surface text-sm">{ev.data.events.map((e) => <li key={e.id} className="flex items-center justify-between gap-3 px-4 py-2.5"><span className="font-medium">{e.home && e.away ? `${e.home} v ${e.away}` : e.name}</span><span className="text-muted">{e.competition} · <span className="num">{e.start_local ?? "TBC"}</span></span></li>)}</ul>
          : <p className="rounded-md border border-dashed border-line px-4 py-6 text-sm text-muted">No stored events for today.</p>}
      </section>
      <Notice title="Research, not advice">Nothing on QUANT90 is a promise of profit. We do not take bets and we do not connect to bookmaker accounts. If you choose to gamble, do it only with money you can afford to lose. <Link to="/responsible-gambling" className="text-accent underline">Responsible gambling</Link></Notice>
    </div>
  );
}

export const EventsPage = () => <><PageHeader title="Event centre" sub="Fixtures, scores and results across sports from our data sources. Free for everyone." /><EventCenter base="" /></>;
export const ResearchPage = () => <><PageHeader title="Research and picks" sub="Every published selection, free and VIP. VIP details are visible to members only." /><PicksView base="" kind="pick" /></>;
export const ParlaysPage = () => <><PageHeader title="Parlay research" sub="Combined-market research. A combined price multiplies the bookmaker's margin, so combinations are harder to beat than single selections." /><PicksView base="" kind="parlay" /></>;
export const TrackPage = () => <><PageHeader title="Track record" sub="The permanent, timestamped record of every published selection." /><TrackerView /><p className="mt-6 text-sm text-muted">Looking for how our models compare with the bookmakers? <Link className="text-accent underline" to="/model-record">See the model-versus-market record</Link> and the <Link className="text-accent underline" to="/forecast-archive">forecast archive</Link> (forecasts recorded before events), negative results included.</p></>;

export function Pricing() {
  const { config, me } = useSession();
  const vip = config?.plans.find((p) => p.code === "vip");
  const rows: [string, boolean, boolean][] = [["Daily sporting events, scores and results", true, true], ["Basic match statistics", true, true], ["Selected public research", true, true], ["Public performance tracker", true, true], ["Limited historical analysis", true, true],
    ["Full published research and selections", false, true], ["Detailed event analysis", false, true], ["Combined-market and parlay research", false, true], ["Advanced statistical comparisons", false, true], ["Historical market analysis", false, true], ["Research notifications", false, true], ["Complete published performance history", false, true]];
  return (
    <div>
      <PageHeader title="Membership" sub="Start free. Upgrade for the full research archive." />
      {!config?.paid_content_enabled && <div className="mb-6"><Notice tone="warn" title="VIP is not on sale yet">Payments and paid content are switched off while legal and payment-provider reviews are completed. You can create a free account today.</Notice></div>}
      <div className="grid gap-5 md:grid-cols-2">
        {[{ name: "Free", price: "$0", feat: rows.filter((r) => r[1]), vip: false }, { name: "VIP", price: vip ? money(vip.price_cents, vip.currency) : "…", feat: rows, vip: true }].map((p) => (
          <Panel key={p.name} title={p.name} right={p.vip ? <Badge tone="accent">Full access</Badge> : undefined}>
            <p className="num text-3xl font-semibold">{p.price}<span className="text-sm font-normal text-muted"> / month</span></p>
            <ul className="mt-4 space-y-2 text-sm">{p.feat.map(([t, f, v]) => <li key={t} className="flex gap-2">{(p.vip ? v : f) ? <Check className="mt-0.5 h-4 w-4 shrink-0 text-pos" aria-hidden /> : <X className="mt-0.5 h-4 w-4 shrink-0 text-muted" aria-hidden />}<span className={!p.vip || f ? "" : "text-ink"}>{t}</span></li>)}</ul>
            <div className="mt-5">{p.vip ? (config?.payments_enabled && config.paid_content_enabled ? <CheckoutButton /> : <Button disabled className="w-full">VIP not yet available</Button>) : <LinkButton to={me ? "/app/today" : "/register"} variant="primary" className="w-full">{me ? "Open dashboard" : "Create free account"}</LinkButton>}</div>
          </Panel>))}
      </div>
      <p className="mt-6 max-w-2xl text-sm text-muted">Membership buys access to published research. It does not buy a promise of results; read the <Link className="text-accent underline" to="/track-record">track record</Link> and the <Link className="text-accent underline" to="/methodology">methodology</Link> first. 18+ only.</p>
    </div>
  );
}

function CheckoutButton() {
  const { me } = useSession();
  const nav = useNavigate();
  const [err, setErr] = useState("");
  return <><Button variant="primary" className="w-full" onClick={async () => { if (!me) return nav("/register"); try { const r = await api<{ url: string }>("/api/billing/checkout", { method: "POST" }); window.location.href = r.url; } catch (e) { setErr((e as Error).message); } }}>Upgrade to VIP</Button>{err && <p role="alert" className="mt-2 text-sm text-neg">{err}</p>}</>;
}

const COUNTRIES: [string, string][] = [["GB", "United Kingdom"], ["US", "United States"], ["CA", "Canada"], ["AU", "Australia"], ["IE", "Ireland"], ["DE", "Germany"], ["FR", "France"], ["ES", "Spain"], ["IT", "Italy"], ["NL", "Netherlands"], ["SE", "Sweden"], ["LB", "Lebanon"], ["AE", "United Arab Emirates"], ["OT", "Other"]];

export function AuthPage({ mode }: { mode: "login" | "register" }) {
  const { me, refresh, config } = useSession();
  const nav = useNavigate();
  const loc = useLocation();
  const [f, setF] = useState({ email: "", password: "", display_name: "", date_of_birth: "", country: "GB", confirm_age: false, accept_terms: false });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  if (me) return <Navigate to={me.role === "admin" ? "/admin" : "/app/today"} replace />;
  const set = (k: string, v: string | boolean) => setF((s) => ({ ...s, [k]: v }));
  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setErr(""); setBusy(true);
    try {
      const body = mode === "login" ? { email: f.email, password: f.password } : { ...f, country: f.country === "OT" ? "XX" : f.country, display_name: f.display_name || null };
      const u = await api<Me>(`/api/auth/${mode}`, { method: "POST", json: body });
      await refresh();
      nav(u.role === "admin" ? "/admin" : (loc.state as { from?: string } | null)?.from ?? "/app/today");
    } catch (x) { setErr(x instanceof ApiError ? x.message : "Something went wrong"); } finally { setBusy(false); }
  };
  return (
    <div className="mx-auto max-w-md">
      <PageHeader title={mode === "login" ? "Log in" : "Create your free account"} sub={mode === "register" ? `You must be at least ${config?.min_age ?? 18} years old.` : undefined} />
      <form onSubmit={submit} className="space-y-4 rounded-md border border-line bg-surface p-5">
        <Field label="Email"><Input type="email" required autoComplete="email" value={f.email} onChange={(e) => set("email", e.target.value)} /></Field>
        <Field label="Password" hint={mode === "register" ? "At least 10 characters." : undefined}><Input type="password" required autoComplete={mode === "login" ? "current-password" : "new-password"} minLength={mode === "register" ? 10 : undefined} value={f.password} onChange={(e) => set("password", e.target.value)} /></Field>
        {mode === "register" && <>
          <Field label="Display name (optional)"><Input value={f.display_name} onChange={(e) => set("display_name", e.target.value)} maxLength={80} /></Field>
          <div className="grid grid-cols-2 gap-3"><Field label="Date of birth"><Input type="date" required value={f.date_of_birth} onChange={(e) => set("date_of_birth", e.target.value)} /></Field>
            <Field label="Country"><NativeSelect value={f.country} onChange={(e) => set("country", e.target.value)}>{COUNTRIES.map(([c, n]) => <option key={c} value={c}>{n}</option>)}</NativeSelect></Field></div>
          <label className="flex gap-2 text-sm"><input type="checkbox" required checked={f.confirm_age} onChange={(e) => set("confirm_age", e.target.checked)} className="mt-1" /><span>I confirm that I am at least {config?.min_age ?? 18} years old and that sports information is lawful where I live.</span></label>
          <label className="flex gap-2 text-sm"><input type="checkbox" required checked={f.accept_terms} onChange={(e) => set("accept_terms", e.target.checked)} className="mt-1" /><span>I accept the <Link className="text-accent underline" to="/terms">terms</Link> and <Link className="text-accent underline" to="/privacy">privacy policy</Link>.</span></label></>}
        {err && <p role="alert" className="text-sm text-neg">{err}</p>}
        <Button variant="primary" type="submit" disabled={busy} className="w-full">{busy ? "Please wait…" : mode === "login" ? "Log in" : "Create account"}</Button>
        <p className="text-center text-sm text-muted">{mode === "login" ? <>New here? <Link className="text-accent underline" to="/register">Create an account</Link></> : <>Already a member? <Link className="text-accent underline" to="/login">Log in</Link></>}</p>
      </form>
    </div>
  );
}

// ---------------------------------------------------------------- text pages
const Prose = ({ children }: { children: ReactNode }) => <div className="max-w-3xl space-y-4 text-[15px] leading-7 [&_h2]:mt-8 [&_h2]:text-lg [&_h2]:font-semibold [&_li]:ml-5 [&_li]:list-disc [&_a]:text-accent [&_a]:underline">{children}</div>;
const Draft = () => <Notice tone="warn" title="Draft pending legal review">This document has not yet been reviewed by a lawyer. It must be reviewed before paid membership is offered.</Notice>;

export const About = () => (<><PageHeader title="About QUANT90" sub="Data over instinct." /><Prose>
  <p>QUANT90 is a sports statistics and research service. It started as a research engine that collects public sports data, builds probability models and tests them honestly against bookmaker prices.</p>
  <p>The tests so far are sobering, and we publish them: the bookmaker's closing price has beaten every model we built, in football and in the NFL. That is why membership here is for research and transparency, not for promises. If a selection is published, you can see the price we saw, our reasoning and how it ended.</p>
  <h2>What we do not do</h2><ul><li>We do not take bets, hold funds or connect to bookmaker accounts.</li><li>We do not publish fabricated testimonials, statistics or results.</li><li>We do not delete losing selections or edit settled ones.</li></ul></Prose></>);

export const Methodology = () => (<><PageHeader title="Methodology" sub="How the data, models and record-keeping work." /><Prose>
  <h2>Data</h2><p>Fixtures, results and statistics come from licensed or openly published sources, collected on a schedule by an automated pipeline. It is scheduled polling, not live monitoring: scores are delayed or historical. Every record carries its source and retrieval time.</p>
  <h2>Models</h2><p>Football uses Elo, Poisson and Dixon-Coles models, calibrated and stacked. NFL uses Elo with expected points added. Tennis uses surface-aware Elo and serve/return rates. Each model uses only information available before the event, is refitted on earlier seasons, and is scored with log loss, Brier score and calibration, with bootstrap intervals.</p>
  <h2>Benchmark</h2><p>The benchmark is the bookmaker's own closing price with the margin removed. In our tests so far the closing price has been more accurate than our models. A model that is less accurate than the market is not an edge.</p>
  <h2>Observed facts and model estimates</h2><p>Published research separates what was observed (prices, scores, statistics, with source and time) from what is estimated (model probabilities, always with an uncertainty range).</p>
  <h2>The permanent record</h2><p>Each published selection is stored with the price observed at publication, in a tamper-evident chain. Settlement is automatic from the final score. Any correction is a new record with a reason; the earlier record stays visible. Performance is hypothetical (1 unit per selection) and includes losing and void selections, sample size and maximum drawdown.</p>
  <h2>What counts as evidence</h2><p>We make no claim of an edge unless a large number of settled selections show a return whose statistical range excludes zero, and even then independent out-of-sample validation is still required.</p></Prose></>);

const FAQS: [string, string][] = [["Do you take bets?", "No. QUANT90 publishes research only. We never take wagers, hold funds or connect to bookmaker accounts."], ["Are the picks guaranteed to win?", "No. Nothing is guaranteed. Many published selections will lose, and all of them stay on the record."], ["Is the data live?", "No. Data is collected on a schedule. Scores are delayed or historical."], ["Who can join?", "Adults only (18+, or higher where the law requires), in places where this kind of information is lawful."], ["What does VIP add?", "Full research and selections, detailed event analysis, combined-market research, advanced comparisons, historical market analysis, notifications and the complete performance history."], ["Can I cancel?", "Yes, at any time once paid membership is available. Access continues until the end of the paid period."], ["Why publish losing picks?", "A record that hides losses is worthless. Showing everything is the only way you can judge the research."], ["Is VIP on sale now?", "Not yet. Payments are switched off while legal and payment reviews are completed."]];
export const Faq = () => (<><PageHeader title="Frequently asked questions" /><div className="max-w-3xl divide-y divide-line rounded-md border border-line bg-surface">{FAQS.map(([q, a]) => <details key={q} className="group px-4 py-3"><summary className="cursor-pointer text-sm font-medium">{q}</summary><p className="mt-2 text-sm text-muted">{a}</p></details>)}</div></>);

export const Terms = () => (<><PageHeader title="Terms and conditions" /><Draft /><Prose><h2>1. Service</h2><p>QUANT90 provides sports statistics and research for information only. It is not betting advice, does not accept bets and does not guarantee outcomes.</p><h2>2. Eligibility</h2><p>You must be at least the minimum age shown at registration, and you are responsible for ensuring the use of this information is lawful where you live.</p><h2>3. Accounts and membership</h2><p>Keep your credentials secret. Paid membership, once offered, renews monthly until cancelled. Prices can change with notice.</p><h2>4. No guarantee</h2><p>Past results do not predict future results. You use the research at your own risk and should never stake money you cannot afford to lose.</p><h2>5. Data and content</h2><p>Third-party data is shown under its publishers' licences. You may not resell or redistribute QUANT90 content.</p><h2>6. Changes</h2><p>We may update these terms; continued use means acceptance.</p></Prose></>);
export const Privacy = () => (<><PageHeader title="Privacy policy" /><Draft /><Prose><h2>What we collect</h2><p>Email address, a password hash (Argon2id), date of birth, country, consent timestamps, subscription status and security logs (such as login times and IP address).</p><h2>Why</h2><p>To run your account, verify your age and eligibility, provide the service and keep it secure.</p><h2>Payments</h2><p>Card details are handled by the payment provider and never reach our servers.</p><h2>Sharing</h2><p>We do not sell personal data. Processors (hosting, payments, email) receive only what they need.</p><h2>Your rights</h2><p>You can ask for access, correction or deletion of your data, subject to records we must keep.</p></Prose></>);
export const ResponsibleGambling = () => { const { config } = useSession(); return (<><PageHeader title="Responsible gambling" /><Prose>
  <p>QUANT90 provides information; it does not take bets. If you gamble, treat it as entertainment with a cost, not a way to make money. No research can remove risk, and the closing bookmaker price has so far been more accurate than our models.</p>
  <h2>Guidelines</h2><ul><li>Only stake money you can afford to lose.</li><li>Set deposit and time limits with your operator before you play.</li><li>Never chase losses.</li><li>Do not gamble under the influence of alcohol or when upset.</li><li>You must be of legal age where you live.</li></ul>
  <h2>If you need help</h2><p>{config?.helpline}</p></Prose></>); };
