export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function api<T>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const headers: Record<string, string> = { "X-Requested-With": "quant90", Accept: "application/json" };
  let body = init.body;
  if (init.json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(init.json);
  }
  const res = await fetch(path, { ...init, body, headers: { ...headers, ...(init.headers as Record<string, string>) }, credentials: "same-origin" });
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const d = await res.json();
      msg = typeof d.detail === "string" ? d.detail : Array.isArray(d.detail) ? d.detail.map((x: { msg: string }) => x.msg).join("; ") : msg;
    } catch { /* not JSON */ }
    throw new ApiError(res.status, msg);
  }
  return (await res.json()) as T;
}

export const qs = (o: Record<string, string | number | boolean | undefined | null>) => {
  const p = new URLSearchParams();
  Object.entries(o).forEach(([k, v]) => v !== undefined && v !== null && v !== "" && p.set(k, String(v)));
  const s = p.toString();
  return s ? `?${s}` : "";
};

// ---- types mirrored from the API
export type Plan = { code: string; name: string; price_cents: number; currency: string; interval: string };
export type Config = { site_name: string; plans: Plan[]; min_age: number; payments_enabled: boolean; paid_content_enabled: boolean; registration_open: boolean; demo_mode: boolean; helpline: string };
export type Me = { id: string; email: string; display_name: string | null; role: "member" | "admin"; plan: string; subscription_status: string; current_period_end: string | null; vip_access: boolean; notify_new_research: boolean };
export type SportEvent = { id: string; sport: string; competition: string; season: string; stage: string | null; date: string; start_local: string | null; start_tz: string | null; name: string | null; home: string | null; away: string | null; home_score: number | null; away_score: number | null; status: string; source: string; retrieved_at: string; freshness: string };
export type Settlement = { outcome: string; profit_units?: number; net_units?: number; settled_at?: string; closing_odds?: number | null; corrected?: boolean; settled_by?: string };
export type PickStatus = { status: string; reasons: string[]; legs_final?: number | null; legs_total?: number | null };
export type Pick = {
  id: string; seq: number; kind: string; tier: "free" | "vip"; sport: string; competition: string; published_at: string; is_demo: boolean; locked: boolean;
  event_name?: string; start_time?: string | null; event_date?: string | null; market?: string | null; settlement?: Settlement;
  title?: string; units?: number; odds?: number; status?: PickStatus; rationale?: string; observed?: Observed;
};
type Observed = { selection: string | null; line: number | null; odds: number; odds_source: string | null; odds_captured_at: string | null; legs: { event_name: string; market: string; selection: string; odds: number; line?: number }[]; stats: { label: string; value: string | number; source?: string }[] };
export type PickDetail = Pick & {
  title: string;
  observed: Observed;
  model_estimate: { name: string | null; probability: number; interval: [number | null, number | null] } | null;
  rationale: string; sources: string[]; validation_note: string | null; record_hash: string;
};
type Group = { gross_profit_units: number; gross_loss_units: number; total_recorded_units: number; pending_units: number; average_odds: number | null; longest_losing_streak: number; won: number; half_won: number; lost: number; half_lost: number; win_rate: number | null; settled_units: number; published: number; settled: number; pending: number; void: number; wins: number; losses: number; pushes: number; hit_rate: number | null; units_profit: number; roi: number | null; max_drawdown_units: number; closing_line_comparison: { n: number; mean_price_vs_close: number | null; note: string } };
export type PeriodRow = { period: string; settled: number; won: number; lost: number; units: number; staked: number; roi: number | null };
export type Tracker = { by_kind: Record<string, Group>; by_tier: Record<string, Group>; by_competition: Record<string, Group>; by_methodology: Record<string, Group>; periods: { daily: PeriodRow[]; weekly: PeriodRow[]; monthly: PeriodRow[] }; overall: Group; roi_interval_95: [number, number] | null; by_sport: Record<string, Group>; by_market: Record<string, Group>; equity_curve: { t: string; units: number }[]; validation: { min_settled_for_any_claim: number; settled: number; edge_claim_permitted: boolean; statement: string }; basis: string; includes_demo: boolean };

export const money = (cents: number, cur = "USD") => new Intl.NumberFormat("en-US", { style: "currency", currency: cur, minimumFractionDigits: cents % 100 ? 2 : 0 }).format(cents / 100);
export const pct = (v: number | null | undefined, d = 1) => (v == null ? "n/a" : `${(v * 100).toFixed(d)}%`);
export const units = (v: number | null | undefined) => (v == null ? "n/a" : `${v >= 0 ? "+" : ""}${v.toFixed(2)}u`);
export const when = (iso: string | null | undefined) => (iso ? new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "n/a");
export const label = (s: string) => s.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());

export type FormRes = { id: string; date: string; competition: string; venue: "H" | "A"; opponent: string; for: number; against: number; result: "W" | "D" | "L"; source: string };
export type FormSummary = { n: number; string: string; matches: FormRes[]; points_per_game: number | null; goals_for_avg: number | null; goals_against_avg: number | null };
export type EventCtx = {
  event: SportEvent & { result_note?: string | null };
  stats: { side?: string; stat: string; value: number | null; entity?: string; source: string }[];
  unavailable: Record<string, string>; sources: string[];
  form?: { home: FormSummary; away: FormSummary };
  head_to_head?: { n: number; a: string; b: string; a_wins: number; b_wins: number; draws: number; matches: FormRes[]; note: string | null };
  as_of?: string; vip_analysis_available: boolean;
};
export type Probs = Record<string, number | string>;
export type VipCtx = {
  market_history: { rows?: { bookmaker?: string; phase: string; odds?: Record<string, number>; implied_fair?: Record<string, number>; overround?: number; market?: string; selection?: string; line?: number | null; odds_decimal?: number | null; source?: string }[]; closing_moneyline_fair?: Probs | null; method?: string; timestamps?: string; sources?: string[]; unavailable?: string };
  forecast: { available: boolean; reason?: string; retrospective?: boolean; model?: string; estimate?: Probs; market_implied?: Probs | null; ratings?: { home: number; away: number; gap: number }; explanation?: string[]; reliability?: { statement: string }; label?: string };
  note: string;
};
export type TeamProfile = { sport: string; name: string; record_last_20: Record<string, number>; form: FormSummary; home: Split; away: Split; recent: FormRes[]; upcoming: SportEvent[]; competitions: string[]; first_result_on_file: string; matches_on_file: number; unavailable: Record<string, string> };
type Split = { n: number; win_rate: number | null; goals_for_avg: number | null; goals_against_avg: number | null };
export type ModelRecord = { available: boolean; warnings?: string[]; reason?: string; run_id?: string; created_at?: string; scope?: string[]; test_from?: string; matches?: number; models?: { model: string; log_loss: number; brier: number; n: number; gap_vs_closing_market: number | null; ci95: [number, number] | null; verdict: string }[]; paper_bets?: Record<string, { n_bets: number; roi: number; roi_ci95: [number, number] }>; headline?: string; paper_note?: string };

type PfProbs = Record<string, number> | null;
export type Prospective = {
  models: { model: string; version: string; recorded: number; abstained: number; pending: number; scored: number; ties_unscored: number; log_loss: number | null; brier: number | null; verdict: string;
    vs_base_rate?: { n: number; mean_log_loss_diff: number; ci95: [number, number] }; vs_market?: { n: number; mean_log_loss_diff: number; ci95: [number, number]; note: string } }[];
  recorded: number; chain: { intact: boolean; records: number; first_bad_seq: number | null }; abstention_reasons: Record<string, number>; rules: string[];
  upcoming: PfRow[]; past: (PfRow & { result: string | null })[];
};
export type PfRow = { seq: number; event_ref: string; sport: string; competition: string; home: string | null; away: string | null; event_date: string; model: string; issued_at: string; probs: PfProbs; abstain_reason: string | null; market: (Record<string, number | string> | null); hash: string };
