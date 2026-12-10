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
export type Settlement = { outcome: string; profit_units?: number; settled_at?: string; closing_odds?: number | null; corrected?: boolean };
export type Pick = {
  id: string; seq: number; kind: string; tier: "free" | "vip"; sport: string; competition: string; published_at: string; is_demo: boolean; locked: boolean;
  event_name?: string; start_time?: string | null; event_date?: string | null; market?: string | null; settlement?: Settlement;
};
export type PickDetail = Pick & {
  title: string;
  observed: { selection: string | null; line: number | null; odds: number; odds_source: string | null; odds_captured_at: string | null; legs: { event_name: string; market: string; selection: string; odds: number; line?: number }[]; stats: { label: string; value: string | number; source?: string }[] };
  model_estimate: { name: string | null; probability: number; interval: [number | null, number | null] } | null;
  rationale: string; sources: string[]; validation_note: string | null; record_hash: string;
};
type Group = { published: number; settled: number; pending: number; void: number; wins: number; losses: number; pushes: number; hit_rate: number | null; units_profit: number; roi: number | null; max_drawdown_units: number; closing_line_comparison: { n: number; mean_price_vs_close: number | null; note: string } };
export type Tracker = { overall: Group; roi_interval_95: [number, number] | null; by_sport: Record<string, Group>; by_market: Record<string, Group>; equity_curve: { t: string; units: number }[]; validation: { min_settled_for_any_claim: number; settled: number; edge_claim_permitted: boolean; statement: string }; basis: string; includes_demo: boolean };

export const money = (cents: number, cur = "USD") => new Intl.NumberFormat("en-US", { style: "currency", currency: cur, minimumFractionDigits: cents % 100 ? 2 : 0 }).format(cents / 100);
export const pct = (v: number | null | undefined, d = 1) => (v == null ? "n/a" : `${(v * 100).toFixed(d)}%`);
export const units = (v: number | null | undefined) => (v == null ? "n/a" : `${v >= 0 ? "+" : ""}${v.toFixed(2)}u`);
export const when = (iso: string | null | undefined) => (iso ? new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "n/a");
export const label = (s: string) => s.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
