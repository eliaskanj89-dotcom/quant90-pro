import { pnl, fromScaled, settleParlay } from "@/lib/accounting";

// Shared ledger logic. `E` is an entities object (service role). Nothing here updates or deletes a Settlement row.
export const rowsOf = (r) => (Array.isArray(r) ? r : r?.items || []);
export const nowIso = () => new Date().toISOString();

export async function auditLog(E, actor, action, target, detail) {
  await E.AuditLog.create({ actor, action, target: String(target || ""), detail: String(detail || "").slice(0, 2000) });
}

export function latestSettlementMap(settlements) {
  const byPick = new Map();
  const sorted = [...settlements].sort((a, b) => String(a.created_date || a.settled_at).localeCompare(String(b.created_date || b.settled_at)));
  for (const s of sorted) byPick.set(s.pick_id, s);
  return byPick;
}

// Idempotent settlement booking. Same result again -> { duplicate: true }. A different result later is a correction
// and needs a reason. `extra` carries provider evidence fields (provider, retrieved_at, rules_version, ...).
export async function settleCore(E, { pickId, result, legResults, evidence, evidenceSource, reason, actor, extra = {} }) {
  const [p] = rowsOf(await E.Pick.filter({ id: pickId }, { limit: 1 }));
  if (!p) throw new Error("Not found");
  if (p.status !== "published") throw new Error("Only published records can be settled");
  const existing = rowsOf(await E.Settlement.filter({ pick_id: pickId }, { sort: "created_date", limit: 50 }));
  let effOdds = p.odds;
  let finalResult = result;
  let legs = null;
  if (p.kind === "parlay") {
    if (!legResults || legResults.length !== (p.legs || []).length) throw new Error("Provide a result for every parlay leg");
    legs = p.legs.map((l, i) => ({ event: l.event, selection: l.selection, odds: l.odds, result: legResults[i] }));
    const sp = settleParlay(legs);
    finalResult = sp.result;
    effOdds = sp.odds || p.odds;
  }
  const latest = existing[existing.length - 1];
  if (latest && latest.result === finalResult && latest.effective_odds === effOdds) return { duplicate: true, id: latest.id };
  if (latest && !reason) throw new Error("A correction needs a reason");
  const pl = fromScaled(pnl(finalResult, effOdds, p.units));
  const row = await E.Settlement.create({
    pick_id: pickId, entry_type: latest ? "correction" : "original", result: finalResult, effective_odds: effOdds, units: p.units,
    pnl_units: pl, leg_results: legs || [], evidence: evidence || "", evidence_source: evidenceSource || "manual entry by administrator",
    reason: reason || "", previous_result: latest?.result || "", settled_by: actor, settled_at: nowIso(), is_demo: !!p.is_demo, ...extra,
  });
  await auditLog(E, actor, latest ? "settlement_correction" : "settle", pickId, `${finalResult} ${pl}u ${reason || ""}`);
  return { id: row.id, result: finalResult, pnl_units: pl };
}
