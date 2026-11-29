import { describe, expect, it } from "vitest";

import {
  actionError,
  allMarked,
  canStart,
  outcomeLine,
  passengerStatusLine,
  plannedLine,
  startHint,
  statusLabel,
  type TripDay,
  tripDayLink,
  type TripDayPassenger,
  waitingCount,
} from "./tripDay";

const at = (time: string, daysAhead = 0) => {
  const date = new Date();
  date.setDate(date.getDate() + daysAhead);
  const [h, m] = time.split(":").map(Number);
  date.setHours(h!, m!, 0, 0);
  return date;
};

const passenger = (name: string, status: TripDayPassenger["status"], changes: Partial<TripDayPassenger> = {}): TripDayPassenger => ({
  requestId: `q-${name}`,
  riderId: `r-${name}`,
  firstName: name,
  pickupLabel: "Osborne St & River Ave",
  pickupOrder: 1,
  plannedPickupAt: at("07:52").toISOString(),
  status,
  markedAt: status === "waiting" ? null : at("07:53").toISOString(),
  ...changes,
});

const day = (changes: Partial<TripDay> = {}): TripDay => ({
  tripId: "t1",
  status: "scheduled",
  direction: "to_campus",
  departureAt: at("07:35").toISOString(),
  canStartFrom: at("07:05").toISOString(),
  startedAt: null,
  completedAt: null,
  plannedArrivalAt: at("08:16").toISOString(),
  campusLabel: "University Centre",
  driver: { id: "d1", firstName: "Maya", rating: 4.8, vehicle: null },
  passengers: [passenger("Priya", "waiting"), passenger("Noah", "waiting")],
  passengerCount: 2,
  viewerRole: "driver",
  ...changes,
});

describe("trip day", () => {
  it("names the status", () => {
    expect(statusLabel(day())).toBe("Not started");
    expect(statusLabel(day({ status: "in_progress" }))).toBe("Under way");
    expect(statusLabel(day({ status: "completed" }))).toBe("Completed");
  });

  it("can start from 30 minutes before departure, and only once", () => {
    expect(canStart(day(), at("07:04"))).toBe(false);
    expect(canStart(day(), at("07:05"))).toBe(true);
    expect(canStart(day({ status: "in_progress" }), at("07:30"))).toBe(false);
  });

  it("says when the trip can be started", () => {
    expect(startHint(day(), at("06:00"))).toBe("You can start from 7:05 AM.");
    const tomorrow = day({ canStartFrom: at("07:05", 1).toISOString() });
    expect(startHint(tomorrow, at("06:00"))).toMatch(/^You can start from \w{3}, \w{3} \d+ at 7:05 AM\.$/);
  });

  it("can be completed once every rider is marked", () => {
    expect(allMarked(day())).toBe(false);
    expect(waitingCount(day())).toBe(2);
    const marked = day({ passengers: [passenger("Priya", "picked_up"), passenger("Noah", "no_show")] });
    expect(allMarked(marked)).toBe(true);
    expect(waitingCount(marked)).toBe(0);
    expect(allMarked(day({ passengers: [] }))).toBe(true);
  });

  it("words each rider's stop and status", () => {
    expect(plannedLine(day(), passenger("Priya", "waiting"))).toBe("Pickup 7:52 AM");
    expect(plannedLine(day({ direction: "from_campus" }), passenger("Priya", "waiting"))).toBe("Drop-off 7:52 AM");
    expect(plannedLine(day(), passenger("Priya", "waiting", { plannedPickupAt: null }))).toBe("Pickup");
    expect(passengerStatusLine(passenger("Priya", "picked_up"))).toBe("Picked up 7:53 AM");
    expect(passengerStatusLine(passenger("Noah", "no_show"))).toBe("No-show");
    expect(passengerStatusLine(passenger("Noah", "waiting"))).toBe("Waiting");
  });

  it("sums up a finished trip", () => {
    expect(outcomeLine(day({ passengers: [passenger("Priya", "picked_up"), passenger("Noah", "no_show")] }))).toBe("1 picked up · 1 no-show");
    expect(outcomeLine(day({ passengers: [passenger("Priya", "picked_up")] }))).toBe("1 picked up");
  });

  it("explains a refused action", () => {
    expect(actionError("passengers_not_marked", day())).toBe("Mark every rider as picked up or a no-show first.");
    expect(actionError("trip_not_in_progress", day())).toMatch(/Start it first/);
    expect(actionError("too_early_to_start", day())).toMatch(/^You can start from/);
    expect(actionError("not_implemented", day())).toBe("Something went wrong. Please try again.");
  });
});

describe("tripDayLink", () => {
  const now = new Date(2026, 11, 2, 7, 0);
  const at = (hours: number) => new Date(now.getTime() + hours * 3_600_000).toISOString();

  it("offers the trip day from 12 hours before departure", () => {
    expect(tripDayLink({ status: "scheduled", departureAt: at(0.5) }, now)).toBe("Start your trip");
    expect(tripDayLink({ status: "scheduled", departureAt: at(12) }, now)).toBe("Start your trip");
    expect(tripDayLink({ status: "scheduled", departureAt: at(13) }, now)).toBeUndefined();
  });

  it("keeps it while the trip is under way and for the summary, never for a cancelled trip", () => {
    expect(tripDayLink({ status: "in_progress", departureAt: at(-0.2) }, now)).toBe("Continue your trip");
    expect(tripDayLink({ status: "completed", departureAt: at(-3) }, now)).toBe("Trip summary");
    expect(tripDayLink({ status: "cancelled", departureAt: at(1) }, now)).toBeUndefined();
  });
});
