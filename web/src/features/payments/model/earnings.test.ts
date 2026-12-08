import { describe, expect, it } from "vitest";

import {
  barHeight,
  bestWeek,
  chartWeeks,
  type Earnings,
  type EarningsTrip,
  formatDate,
  formatMoney,
  formatWholeDollars,
  isThisWeek,
  pageRange,
  pendingLine,
  periodLine,
  ridersLine,
  totalTitle,
  tripDate,
  tripLine,
  tripsLine,
  weekLabel,
} from "./earnings";

const earnings = (changes: Partial<Earnings> = {}): Earnings => ({
  period: { kind: "term", label: "Fall term 2026", startsOn: "2026-09-02", endsOn: "2026-12-18" },
  currency: "CAD",
  totalCents: 28640,
  pendingCents: 1860,
  settledCents: 26780,
  tripCount: 24,
  seatCount: 61,
  pendingTripCount: 2,
  nextPayoutOn: "2026-10-09",
  weeks: [],
  ...changes,
});

const trip = (changes: Partial<EarningsTrip> = {}): EarningsTrip => ({
  tripId: "t1",
  departureAt: new Date(2026, 9, 2, 7, 35).toISOString(),
  direction: "to_campus",
  riderCount: 3,
  amountCents: 1140,
  status: "pending",
  settlesOn: "2026-10-09",
  ...changes,
});

describe("earnings", () => {
  it("formats money and dates", () => {
    expect(formatMoney(28640)).toBe("$286.40");
    expect(formatMoney(123456)).toBe("$1,234.56");
    expect(formatMoney(0)).toBe("$0.00");
    expect(formatWholeDollars(4520)).toBe("$45");
    expect(formatWholeDollars(4880)).toBe("$49");
    expect(formatWholeDollars(123456)).toBe("$1,235");
    expect(formatDate("2026-10-09")).toBe("Fri, Oct 9");
  });

  it("describes the period and the totals", () => {
    expect(periodLine(earnings().period)).toBe("Fall term 2026 · Sep 2 – Dec 18");
    expect(periodLine({ kind: "all", label: "All time", startsOn: null, endsOn: null })).toBe("All time");
    expect(totalTitle("term")).toBe("Total earned this term");
    expect(totalTitle("all")).toBe("Total earned");
    expect(tripsLine(earnings())).toBe("24 trips · 61 rider seats shared");
    expect(tripsLine(earnings({ tripCount: 1, seatCount: 1 }))).toBe("1 trip · 1 rider seat shared");
  });

  it("says when the pending amount pays out", () => {
    expect(pendingLine(earnings())).toBe("2 trips · pays out Fri, Oct 9");
    expect(pendingLine(earnings({ pendingCents: 0, pendingTripCount: 0, nextPayoutOn: null }))).toBe("Nothing waiting to be paid out");
  });

  it("labels the weeks and finds this one", () => {
    const today = new Date(2026, 9, 7, 12);
    expect(isThisWeek("2026-10-05", today)).toBe(true);
    expect(isThisWeek("2026-09-28", today)).toBe(false);
    expect(weekLabel("2026-10-05", today)).toBe("This week");
    expect(weekLabel("2026-09-07", today)).toBe("Sep 7");
  });

  it("charts the last 8 weeks with bars relative to the best", () => {
    const weeks = Array.from({ length: 12 }, (_, i) => ({ weekStart: `2026-09-${String(i + 1).padStart(2, "0")}`, amountCents: i * 100 }));
    expect(chartWeeks(weeks)).toHaveLength(8);
    expect(chartWeeks(weeks)[0]!.amountCents).toBe(400);
    expect(bestWeek(weeks)).toBe(1100);
    expect(bestWeek([])).toBe(0);
    expect(barHeight(550, 1100)).toBe(50);
    expect(barHeight(1, 1100)).toBe(3);
    expect(barHeight(0, 1100)).toBe(0);
  });

  it("describes a trip", () => {
    expect(tripLine(trip())).toBe("To campus · 7:35 AM");
    expect(tripLine(trip({ direction: "from_campus", departureAt: new Date(2026, 9, 2, 16, 30).toISOString() }))).toBe("From campus · 4:30 PM");
    expect(tripDate(trip())).toBe("Fri, Oct 2");
    expect(ridersLine(1)).toBe("1 rider");
    expect(ridersLine(3)).toBe("3 riders");
  });

  it("says which trips a page shows", () => {
    expect(pageRange(0, 8, 61)).toBe("1–8 of 61");
    expect(pageRange(8, 8, 61)).toBe("9–16 of 61");
    expect(pageRange(56, 5, 61)).toBe("57–61 of 61");
    expect(pageRange(0, 0, 0)).toBe("0 of 0");
  });
});
