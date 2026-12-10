import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { FaqList, HowWeCount, PlayCard, statusOf } from "../pages/site";
import type { Pick } from "../lib/api";

const base: Pick = { id: "1", seq: 1, kind: "pick", tier: "free", sport: "football", competition: "League", published_at: "2026-12-10T09:00:00Z", is_demo: false, locked: false,
  title: "Home to win", event_name: "A v B", odds: 2.1, units: 2, settlement: { outcome: "pending" }, status: { status: "pending", reasons: [] } };
const wrap = (ui: React.ReactNode) => render(<QueryClientProvider client={new QueryClient()}><MemoryRouter>{ui}</MemoryRouter></QueryClientProvider>);

describe("status presentation", () => {
  it("maps every settlement state to wording and a tone", () => {
    expect(statusOf(base).text).toBe("Pending");
    expect(statusOf({ ...base, settlement: { outcome: "half_win" } }).tone).toBe("pos");
    expect(statusOf({ ...base, settlement: { outcome: "loss" } }).tone).toBe("neg");
    expect(statusOf({ ...base, status: { status: "partial", reasons: [], legs_final: 1, legs_total: 3 } }).text).toBe("Partly settled 1/3");
    expect(statusOf({ ...base, status: { status: "postponed", reasons: [] } }).text).toBe("Postponed");
    expect(statusOf({ ...base, status: { status: "review", reasons: ["x"] } }).text).toBe("Under review");
    expect(statusOf({ ...base, status: { status: "disputed", reasons: [] } }).text).toBe("Disputed");
  });
});

describe("play card", () => {
  it("shows the recorded odds, units and status", () => {
    wrap(<ul><PlayCard p={base} /></ul>);
    expect(screen.getByText("Home to win")).toBeTruthy();
    expect(screen.getByText("2.10")).toBeTruthy();
    expect(screen.getByText("2u stake")).toBeTruthy();
  });
  it("never renders restricted content for a locked entry", () => {
    wrap(<ul><PlayCard p={{ ...base, locked: true, tier: "vip", title: undefined, event_name: undefined, odds: undefined }} /></ul>);
    expect(screen.queryByText("Home to win")).toBeNull();
    expect(screen.getByText(/VIP play/)).toBeTruthy();
    expect(screen.getByRole("link", { name: "Sign in" })).toBeTruthy();
  });
});

describe("static content", () => {
  it("states the accounting conventions and the honest FAQ answers", () => {
    wrap(<><HowWeCount /><FaqList /></>);
    expect(screen.getByText(/Half won pays half the win/)).toBeTruthy();
    expect(screen.getByText("Is there a profitable edge?")).toBeTruthy();
  });
});
