import { toScaled, pnl, fromScaled } from "@/lib/accounting";
import { settleCore, auditLog, rowsOf, nowIso } from "@/lib/ledger";

// Protocol between the Python research engine and this app.
// Request: POST JSON body, headers x-q90-timestamp (unix seconds) and x-q90-signature = hex(HMAC-SHA256(secret, `${ts}.${body}`)).
// Every action is idempotent: sending it twice changes nothing the second time.

const enc = new TextEncoder();
const hex = (buf) => [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");

export async function sign(secret, ts, body) {
  const key = await crypto.subtle.importKey("raw", enc.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return hex(await crypto.subtle.sign("HMAC", key, enc.encode(`${ts}.${body}`)));
}

function safeEqual(a, b) {
  if (a.length !== b.length) return false;
  let d = 0;
  for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return d === 0;
}

export async function verifySignature(secret, ts, body, signature, nowMs = Date.now(), skewSec = 300) {
  if (!secret || !ts || !signature) return false;
  const t = Number(ts);
  if (!Number.isFinite(t) || Math.abs(nowMs / 1000 - t) > skewSec) return false;
  return safeEqual(await sign(secret, ts, body), String(signature));
}

const DEC = /^\d+(\.\d{1,4})?$/;
const RESULT_MAP = { win: "won", loss: "lost", void: "void", push: "push", half_win: "half_won", half_loss: "half_lost" };
const EDITABLE = ["draft", "research_pending", "data_incomplete", "under_review"];

const str = (v, n) => (v == null ? "" : String(v).slice(0, n));

function pickFields(r) {
  if (!DEC.test(String(r.odds)) || !DEC.test(String(r.units))) throw new Error("odds and units must be decimal strings");
  if (toScaled(r.odds) < 10000n) throw new Error("odds must be at least 1.0");
  const legs = (r.legs || []).map((l) => ({ event: str(l.event, 200), market: str(l.market, 120), selection: str(l.selection, 200), odds: String(l.odds), event_id: str(l.event_id, 64) }));
  if (r.kind === "parlay" && legs.length < 2) throw new Error("parlay needs two or more legs");
  return {
    kind: r.kind === "parlay" ? "parlay" : "single", sport: str(r.sport, 40), competition: str(r.competition, 120), event: str(r.event, 200),
    event_start: str(r.event_start, 40), market: str(r.market, 120), selection: str(r.selection, 200), odds: String(r.odds), units: String(r.units),
    legs, tier: r.tier === "vip" ? "vip" : "free", rationale_public: str(r.rationale_public, 4000), rationale_vip: str(r.rationale_vip, 8000),
    rights_class: str(r.rights_class, 40) || "unknown", data_sources: str(r.data_sources, 1000), event_id: str(r.event_id, 64), market_code: str(r.market_code, 20),
    line: r.line == null ? "" : String(r.line), methodology_version: str(r.methodology_version, 80), validation_status: str(r.validation_status, 500),
    limitations: str(r.limitations, 1000), is_demo: !!r.is_demo,
  };
}

async function findByRef(E, ref) {
  return rowsOf(await E.Pick.filter({ research_ref: ref }, { limit: 2 }))[0] || null;
}

export async function handleBridge(E, body) {
  switch (body.action) {
    case "upsert_research": {
      const out = { created: 0, updated: 0, locked: 0, errors: [] };
      for (const r of (body.records || []).slice(0, 200)) {
        try {
          if (!r.research_ref) throw new Error("research_ref required");
          const f = pickFields(r);
          const cur = await findByRef(E, r.research_ref);
          if (!cur) {
            await E.Pick.create({ ...f, research_ref: String(r.research_ref), status: "under_review" });
            out.created++;
          } else if (EDITABLE.includes(cur.status)) {
            await E.Pick.update(cur.id, f);
            out.updated++;
          } else out.locked++; // approved, scheduled, published and rejected records are never overwritten
        } catch (e) {
          out.errors.push({ research_ref: r.research_ref, error: e.message });
        }
      }
      return out;
    }
    case "pull_decisions": {
      const picks = rowsOf(await E.Pick.filter({ status: { $in: ["approved", "scheduled", "rejected"] } }, { sort: "-updated_date", limit: 500 }));
      return { decisions: picks.filter((p) => p.research_ref).map((p) => ({ research_ref: p.research_ref, status: p.status, publish_at: p.publish_at || null, reviewed_by: p.reviewed_by || "", review_note: p.review_note || "" })) };
    }
    case "mark_published": {
      const out = { updated: 0, unchanged: 0, errors: [] };
      for (const r of (body.records || []).slice(0, 200)) {
        const cur = await findByRef(E, r.research_ref);
        if (!cur) { out.errors.push({ research_ref: r.research_ref, error: "unknown record" }); continue; }
        if (cur.status === "published") { out.unchanged++; continue; }
        if (!["approved", "scheduled"].includes(cur.status)) { out.errors.push({ research_ref: r.research_ref, error: `status ${cur.status} cannot be published` }); continue; }
        await E.Pick.update(cur.id, { status: "published", published_at: str(r.published_at, 40), ledger_seq: String(r.ledger_seq ?? ""), ledger_hash: str(r.ledger_hash, 64) });
        await auditLog(E, "research-engine", "published_by_engine", cur.id, `ledger seq ${r.ledger_seq}`);
        out.updated++;
      }
      return out;
    }
    case "settlements": {
      const out = { booked: 0, duplicate: 0, mismatch: [], review: [], errors: [] };
      for (const r of (body.records || []).slice(0, 200)) {
        try {
          const p = await findByRef(E, r.research_ref);
          if (!p) throw new Error("unknown record");
          if (p.status !== "published") throw new Error("not published");
          const result = RESULT_MAP[r.result];
          const legResults = (r.leg_results || []).map((x) => RESULT_MAP[x]);
          if (!result && p.kind !== "parlay") throw new Error("unknown result " + r.result);
          // cross-check: this ledger recomputes the profit with decimal arithmetic and compares with the engine's own figure
          let check = "not_checked";
          if (p.kind === "single" && r.engine_profit_per_unit != null) {
            const mine = Number(fromScaled(pnl(result, p.odds, "1")));
            if (Math.abs(mine - Number(r.engine_profit_per_unit)) > 0.0005) {
              out.mismatch.push({ research_ref: r.research_ref, ledger: mine, engine: Number(r.engine_profit_per_unit) });
              await auditLog(E, "research-engine", "settlement_mismatch", p.id, `ledger ${mine} vs engine ${r.engine_profit_per_unit}`);
              continue;
            }
            check = "match";
          }
          const existing = rowsOf(await E.Settlement.filter({ pick_id: p.id }, { limit: 1 }));
          if (existing.length) {
            // an automatic push never overwrites a booked settlement; a different result needs a human correction
            const same = existing[0].result === result;
            if (same || p.kind === "parlay") { out.duplicate++; continue; }
            out.review.push({ research_ref: r.research_ref, reason: `engine says ${result}, ledger has ${existing[0].result}` });
            await auditLog(E, "research-engine", "settlement_conflict", p.id, `engine ${result} vs ledger ${existing[0].result}`);
            continue;
          }
          const res = await settleCore(E, {
            pickId: p.id, result, legResults: p.kind === "parlay" ? legResults : undefined, evidence: str(JSON.stringify(r.evidence || {}), 1500),
            evidenceSource: str(r.provider, 200), actor: "research-engine",
            extra: { provider: str(r.provider, 120), retrieved_at: str(r.retrieved_at, 40), rules_version: str(r.rules_version, 40), engine_profit_per_unit: r.engine_profit_per_unit == null ? "" : String(r.engine_profit_per_unit), reconciliation: check, closing_odds: r.closing_odds == null ? "" : String(r.closing_odds) },
          });
          if (res.duplicate) out.duplicate++; else out.booked++;
        } catch (e) {
          out.errors.push({ research_ref: r.research_ref, error: e.message });
        }
      }
      return out;
    }
    case "heartbeat": {
      await E.JobRun.create({ job: str(body.job, 60), status: ["success", "failed", "partial"].includes(body.status) ? body.status : "failed", started_at: str(body.started_at, 40), finished_at: str(body.finished_at, 40) || nowIso(), detail: str(body.detail, 1500), metrics: str(JSON.stringify(body.metrics || {}), 2000), runner: str(body.runner, 60) });
      return { ok: true };
    }
    case "health": {
      await E.HealthSnapshot.create({ reported_at: nowIso(), payload: str(JSON.stringify(body.payload || {}), 60000) });
      return { ok: true };
    }
    case "export_page": {
      const allowed = ["Pick", "Settlement", "AuditLog", "Setting", "Membership", "JobRun"];
      if (!allowed.includes(body.entity)) throw new Error("entity not exportable");
      const q = { sort: "created_date", limit: 500 };
      if (body.cursor) q.cursor = body.cursor;
      const r = await E[body.entity].filter({}, q);
      return { items: rowsOf(r), next_cursor: r?.next_cursor || null, has_more: !!r?.has_more };
    }
    default:
      throw new Error("unknown action");
  }
}
