import { describe, expect, it } from "vitest";

import type { TripDay, TripDayPassenger } from "@/features/drive";

import { carLine, headline, myEntry, riderStatusLabel, riderTripDayHref, riderTripDayLink, stops } from "./riderTripDay";

const at = (hhmm: string) => {
  const [h, m] = hhmm.split(":").map(Number);
  const d = new Date(2026, 11, 2, h, m);
  return d.toISOString();
};

const me = (changes: Partial<TripDayPassenger> = {}): TripDayPassenger => ({
  requestId: "q1",
  riderId: "r1",
  firstName: "Maya",
  pickupLabel: "Osborne St & River Ave",
  pickupOrder: 1,
  plannedPickupAt: at("07:52"),
  status: "waiting",
  markedAt: null,
  ...changes,
});

const day = (changes: Partial<TripDay> = {}): TripDay => ({
  tripId: "t1",
  status: "scheduled",
  direction: "to_campus",
  departureAt: at("07:40"),
  canStartFrom: at("07:10"),
  startedAt: null,
  completedAt: null,
  plannedArrivalAt: at("08:16"),
  campusLabel: "University Centre",
  driver: { id: "d1", firstName: "Andrew", rating: 4.8, vehicle: { make: "Mazda", model: "3", colour: "Black", plate: "GDR418" } },
  passengers: [me()],
  passengerCount: 2,
  viewerRole: "rider",
  ...changes,
});

describe("rider trip day", () => {
  it("links to the rider's page and finds their own entry", () => {
    expect(riderTripDayHref("t1")).toBe("/ride/trip/t1/day");
    expect(myEntry(day())?.requestId).toBe("q1");
    expect(myEntry(day({ passengers: [] }))).toBeUndefined();
    expect(myEntry(day({ viewerRole: "driver" }))).toBeUndefined();
  });

  it("labels the status for a rider", () => {
    expect(riderStatusLabel(day())).toBe("Scheduled");
    expect(riderStatusLabel(day({ status: "in_progress" }))).toBe("Under way");
    expect(riderStatusLabel(day({ status: "completed" }))).toBe("Completed");
  });

  it("says when and where to be before the trip starts", () => {
    expect(headline(day(), me())).toEqual({
      title: "Pickup at 7:52 AM",
      text: "Be at Osborne St & River Ave a few minutes early. This page updates when Andrew starts the trip.",
    });
    expect(headline(day(), me({ plannedPickupAt: null })).title).toBe("Departs 7:40 AM");
  });

  it("tells the rider to head out once the driver starts", () => {
    expect(headline(day({ status: "in_progress" }), me())).toEqual({
      title: "Andrew is on the way",
      text: "Head to Osborne St & River Ave now. Planned pickup 7:52 AM.",
    });
  });

  it("shows the arrival once picked up, and the drop-off leaving campus", () => {
    expect(headline(day({ status: "in_progress" }), me({ status: "picked_up" })).text).toBe("Arriving at University Centre around 8:16 AM.");
    expect(headline(day({ status: "in_progress", direction: "from_campus" }), me({ status: "picked_up" })).text).toBe(
      "Drop-off at Osborne St & River Ave around 7:52 AM.",
    );
  });

  it("explains a no-show and a finished trip", () => {
    expect(headline(day({ status: "completed" }), me({ status: "no_show" })).title).toBe("You were marked as a no-show");
    expect(headline(day({ status: "completed", completedAt: at("08:15") }), me({ status: "picked_up" }))).toEqual({
      title: "Trip complete",
      text: "Finished at 8:15 AM. Thanks for riding with Andrew. Your share will be charged to your card.",
    });
  });

  it("lists the pickup and drop-off in the trip's direction", () => {
    expect(stops(day(), me())).toEqual([
      { kind: "pickup", eyebrow: "Pickup · 7:52 AM", label: "Osborne St & River Ave" },
      { kind: "dropoff", eyebrow: "Drop-off · 8:16 AM", label: "University Centre" },
    ]);
    expect(stops(day({ direction: "from_campus" }), me({ plannedPickupAt: null }))).toEqual([
      { kind: "pickup", eyebrow: "Pickup · 7:40 AM", label: "University Centre" },
      { kind: "dropoff", eyebrow: "Drop-off", label: "Osborne St & River Ave" },
    ]);
  });

  it("describes the car", () => {
    expect(carLine(day())).toBe("Black Mazda 3");
    expect(carLine(day({ driver: { id: "d1", firstName: "Andrew", rating: null, vehicle: null } }))).toBeUndefined();
  });
});

describe("riderTripDayLink", () => {
  const now = new Date(2026, 11, 2, 7, 0);
  const at = (hours: number) => new Date(now.getTime() + hours * 3_600_000).toISOString();

  it("offers the trip day from 12 hours before departure, also once departure has passed", () => {
    expect(riderTripDayLink({ status: "scheduled", departureAt: at(12) }, now)).toBe("Your trip today");
    expect(riderTripDayLink({ status: "scheduled", departureAt: at(-0.1) }, now)).toBe("Your trip today");
    expect(riderTripDayLink({ status: "scheduled", departureAt: at(13) }, now)).toBeUndefined();
  });

  it("follows the trip while it's under way and afterwards, never a cancelled one", () => {
    expect(riderTripDayLink({ status: "in_progress", departureAt: at(-0.2) }, now)).toBe("Follow your trip");
    expect(riderTripDayLink({ status: "completed", departureAt: at(-3) }, now)).toBe("Trip summary");
    expect(riderTripDayLink({ status: "cancelled", departureAt: at(1) }, now)).toBeUndefined();
  });
});
