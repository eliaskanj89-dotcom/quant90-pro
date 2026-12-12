// Test double for the Base44 app's bridge route. It runs the REAL handleBridge/settleCore/accounting code
// (copied verbatim into base44-app/src/lib) against an in-memory entity store. It is NOT the deployed app:
// it proves the protocol and ledger logic, not Base44 hosting. Test-only endpoints start with /_.
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import os from "node:os";
import { fileURLToPath, pathToFileURL } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const lib = path.join(here, "../../base44-app/src/lib");
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "q90-lib-"));
for (const f of ["accounting.js", "ledger.js", "bridge-core.js"]) {
  fs.writeFileSync(path.join(tmp, f), fs.readFileSync(path.join(lib, f), "utf8").replace(/@\/lib\/(\w[\w-]*)/g, "./$1.js"));
}
const core = await import(pathToFileURL(path.join(tmp, "bridge-core.js")).href);
const acc = await import(pathToFileURL(path.join(tmp, "accounting.js")).href);

const SECRET = process.env.FAKE_BRIDGE_SECRET || "test-secret-not-real";
const store = {};
let seq = 0;
const match = (row, q) => Object.entries(q || {}).every(([k, v]) => (v && typeof v === "object" && v.$in ? v.$in.includes(row[k]) : row[k] === v));
const entity = (name) => {
  store[name] = store[name] || [];
  return {
    async filter(q, opts = {}) {
      let rows = store[name].filter((r) => match(r, q));
      const s = opts.sort;
      if (s) { const k = s.replace("-", ""); rows = [...rows].sort((a, b) => String(a[k] ?? "").localeCompare(String(b[k] ?? ""))); if (s.startsWith("-")) rows.reverse(); }
      return rows.slice(0, opts.limit || 100).map((r) => ({ ...r }));
    },
    async create(d) { const r = { ...d, id: `${name}-${++seq}`, created_date: new Date(Date.now() + seq).toISOString(), updated_date: new Date().toISOString() }; store[name].push(r); return { ...r }; },
    async update(id, d) { const r = store[name].find((x) => x.id === id); Object.assign(r, d, { updated_date: new Date().toISOString() }); return { ...r }; },
  };
};
const E = new Proxy({}, { get: (_, n) => entity(n) });
let fault = { n: 0, code: 503 };
const log = [];

const server = http.createServer(async (req, res) => {
  let raw = "";
  for await (const c of req) raw += c;
  const send = (code, obj) => { res.writeHead(code, { "content-type": "application/json" }); res.end(JSON.stringify(obj)); };
  try {
    if (req.url === "/_state") return send(200, { store, log });
    if (req.url === "/_fault") { fault = JSON.parse(raw); return send(200, fault); }
    if (req.url === "/_decide") { // simulates an administrator acting in the website: approve / schedule / reject
      const d = JSON.parse(raw);
      const p = store.Pick.find((x) => x.research_ref === d.research_ref);
      Object.assign(p, { status: d.status, publish_at: d.publish_at || null, reviewed_by: d.reviewed_by || "admin@test", review_note: d.review_note || "" });
      return send(200, { ok: true });
    }
    if (req.url === "/_summary") return send(200, acc.summarize((store.Settlement || []).map((s) => ({ result: s.result, odds: s.effective_odds, units: s.units }))));
    if (req.url !== "/bridge") return send(404, { error: "not found" });
    log.push(req.headers["x-q90-timestamp"]);
    if (fault.n > 0) { fault.n--; return send(fault.code, { error: "injected fault" }); }
    const ok = await core.verifySignature(SECRET, req.headers["x-q90-timestamp"], raw, req.headers["x-q90-signature"]);
    if (!ok) return send(401, { error: "bad signature" });
    return send(200, await core.handleBridge(E, JSON.parse(raw)));
  } catch (e) {
    return send(400, { error: e.message });
  }
});
server.listen(Number(process.env.PORT || 0), "127.0.0.1", () => console.log(`READY ${server.address().port}`));
