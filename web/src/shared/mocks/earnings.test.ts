// @vitest-environment node

import { afterAll, afterEach, beforeAll, describe, expect, it } from "vitest";

import { server } from "./server";

beforeAll(() => server.listen({ onUnhandledFrame: "error" }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

const get = async (path: string) => (await fetch(`http://localhost/api/payments${path}`)).json();

describe("earnings mock", () => {
  it("adds up: pending plus settled, and the weeks, make the total", async () => {
    const term = await get("/earnings?period=term");
    expect(term.period.label).toBe("Fall term 2026");
    expect(term.pendingCents + term.settledCents).toBe(term.totalCents);
    expect(term.weeks.reduce((sum: number, w: { amountCents: number }) => sum + w.amountCents, 0)).toBe(term.totalCents);
    const all = await get("/earnings?period=all");
    expect(all.tripCount).toBeGreaterThan(term.tripCount);
  });

  it("pages the trips, most recent first", async () => {
    const first = await get("/earnings/trips?period=term&limit=10");
    expect(first.items).toHaveLength(10);
    expect(first.nextCursor).toBe("10");
    expect(Date.parse(first.items[0].departureAt)).toBeGreaterThan(Date.parse(first.items[9].departureAt));
    const second = await get(`/earnings/trips?period=term&limit=10&cursor=${first.nextCursor}`);
    expect(second.items[0].tripId).not.toBe(first.items[0].tripId);
  });
});
