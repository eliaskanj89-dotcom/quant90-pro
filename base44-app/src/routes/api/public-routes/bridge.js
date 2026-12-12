import { createFileRoute } from "@tanstack/react-router";
import { secrets } from "base44:runtime";
import { verifyCaller } from "@/lib/auth-middleware";
import { handleBridge, verifySignature } from "@/lib/bridge-core";

// Public URL, protected by an HMAC signature over the body and a timestamp (replay window 5 minutes).
// Only the research engine, which holds BRIDGE_SECRET, can call it. The secret never reaches the browser.
const verify = async ({ request }) => {
  const body = await request.clone().text(); // clone: the handler reads the body again
  const ok = await verifySignature(secrets.get("BRIDGE_SECRET"), request.headers.get("x-q90-timestamp"), body, request.headers.get("x-q90-signature"));
  return ok ? { name: "research-engine" } : null;
};

export const Route = createFileRoute("/api/public-routes/bridge")({
  server: {
    middleware: [verifyCaller(verify)],
    handlers: {
      POST: async ({ request, context }) => {
        let body;
        try {
          body = JSON.parse(await request.text());
        } catch {
          return Response.json({ error: "invalid json" }, { status: 400 });
        }
        try {
          const E = context.getBase44().asServiceRole.entities;
          return Response.json(await handleBridge(E, body));
        } catch (e) {
          return Response.json({ error: e.message || "failed" }, { status: 400 });
        }
      },
    },
  },
});
