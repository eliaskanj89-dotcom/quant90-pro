// Decimal-safe unit accounting. Values are scaled integers (1e-4) held in BigInt.
// Formulas (recorded decimal odds O, recorded units U):
//   won: U*(O-1)   lost: -U   void/push: 0   half_won: U*(O-1)/2   half_lost: -U/2
// Rounding: half away from zero at 4 decimals. Pending records are excluded from settled stats.

const S = 10000n;

export function toScaled(v) {
  const s = String(v).trim();
  if (!/^-?\d+(\.\d{1,4})?$/.test(s)) throw new Error("Invalid decimal: " + s);
  const neg = s.startsWith("-");
  const [i, f = ""] = s.replace("-", "").split(".");
  const n = BigInt(i) * S + BigInt((f + "0000").slice(0, 4));
  return neg ? -n : n;
}

export function fromScaled(n) {
  const neg = n < 0n;
  const a = neg ? -n : n;
  const out = `${a / S}.${String(a % S).padStart(4, "0")}`;
  return neg ? "-" + out : out;
}

// product of two scaled values, rounded half away from zero back to scale 1e-4
function mul(a, b) {
  const p = a * b; // scale 1e-8
  const neg = p < 0n;
  const ap = neg ? -p : p;
  const r = (ap + S / 2n) / S;
  return neg ? -r : r;
}

function divInt(a, d) {
  const neg = a < 0n;
  const aa = neg ? -a : a;
  const r = (aa * 2n + d) / (2n * d);
  return neg ? -r : r;
}

export const RESULTS = ["won", "lost", "void", "push", "half_won", "half_lost"];

export function pnl(result, odds, units) {
  const O = toScaled(odds);
  const U = toScaled(units);
  if (O < 10000n) throw new Error("Decimal odds must be at least 1.0000");
  switch (result) {
    case "won": return mul(U, O - S);
    case "lost": return -U;
    case "void":
    case "push": return 0n;
    case "half_won": return divInt(mul(U, O - S), 2n);
    case "half_lost": return divInt(-U, 2n);
    default: throw new Error("Unsupported result: " + result);
  }
}

// Parlay: void legs drop out; any lost leg loses; all void -> void.
export function settleParlay(legs) {
  const live = legs.filter((l) => l.result !== "void" && l.result !== "push");
  if (legs.some((l) => l.result === "lost")) return { result: "lost", odds: null };
  if (live.length === 0) return { result: "void", odds: null };
  if (live.some((l) => !["won"].includes(l.result))) throw new Error("Half results on parlay legs need manual review");
  let o = S;
  for (const l of live) o = mul(o, toScaled(l.odds));
  return { result: "won", odds: fromScaled(o) };
}

// rows: [{ result, odds, units }] already the latest effective settlement per record, chronological.
export function summarize(rows) {
  let net = 0n, gross = 0n, loss = 0n, exposure = 0n, oddsSum = 0n;
  let w = 0, l = 0, v = 0, hw = 0, hl = 0;
  let peak = 0n, cum = 0n, maxDd = 0n, streak = 0, longest = 0;
  const curve = [];
  for (const r of rows) {
    const p = pnl(r.result, r.odds, r.units);
    const u = toScaled(r.units);
    net += p; cum += p;
    if (p > 0n) gross += p; else if (p < 0n) loss += -p;
    if (r.result === "won") w++; else if (r.result === "lost") l++;
    else if (r.result === "half_won") hw++; else if (r.result === "half_lost") hl++;
    else v++;
    if (r.result !== "void" && r.result !== "push") exposure += u;
    oddsSum += toScaled(r.odds);
    if (cum > peak) peak = cum;
    if (peak - cum > maxDd) maxDd = peak - cum;
    if (p < 0n) { streak++; if (streak > longest) longest = streak; } else if (p > 0n) streak = 0;
    curve.push(fromScaled(cum));
  }
  const n = rows.length;
  // ROI denominator: settled exposure (units staked on non-void records)
  const roi = exposure > 0n ? mul((net * S) / exposure, 100n * S) : null;
  const decided = w + l + hw + hl;
  return {
    settled: n,
    wins: w, losses: l, halfWins: hw, halfLosses: hl, voids: v,
    netUnits: fromScaled(net),
    grossGains: fromScaled(gross),
    grossLosses: fromScaled(loss),
    exposure: fromScaled(exposure),
    roiPct: roi === null ? null : fromScaled(roi),
    winRatePct: decided > 0 ? fromScaled((BigInt(w) * 100n * S) / BigInt(decided)) : null,
    avgOdds: n > 0 ? fromScaled(oddsSum / BigInt(n)) : null,
    maxDrawdown: fromScaled(maxDd),
    longestLosingStreak: longest,
    curve,
  };
}
