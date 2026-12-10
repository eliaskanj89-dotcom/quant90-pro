import { render, screen, fireEvent } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { DataTable, createColumnHelper, features } from "../ui/DataTable";
import type { Col } from "../ui/DataTable";
import { label, money, pct, units } from "../lib/api";
import { Locked } from "../ui";

type R = { n: string; v: number };
const h = createColumnHelper<typeof features, R>();
const cols = h.columns([h.accessor("n", { header: "Name" }), h.accessor("v", { header: "Value" })]) as Col<R>[];

describe("formatters", () => {
  it("formats money, percent and units without inventing values", () => {
    expect(money(2999)).toBe("$29.99");
    expect(pct(null)).toBe("n/a");
    expect(pct(0.1234)).toBe("12.3%");
    expect(units(undefined)).toBe("n/a");
    expect(units(-1.5)).toBe("-1.50u");
    expect(label("half_win")).toBe("Half win");
  });
});

describe("DataTable", () => {
  it("renders rows and sorts when a header is clicked", () => {
    render(<DataTable data={[{ n: "b", v: 2 }, { n: "a", v: 9 }]} columns={cols} />);
    const names = () => screen.getAllByRole("row").slice(1).map((r) => r.textContent);
    expect(names()).toEqual(["b2", "a9"]);
    fireEvent.click(screen.getByRole("button", { name: /Name/ }));
    expect(names()).toEqual(["a9", "b2"]);
  });
  it("shows an empty message", () => {
    render(<DataTable data={[]} columns={cols} empty="Nothing here" />);
    expect(screen.getByText("Nothing here")).toBeTruthy();
  });
});

describe("Locked", () => {
  it("says what is locked without leaking content", () => {
    render(<Locked />);
    expect(screen.getByText(/VIP/)).toBeTruthy();
  });
});
