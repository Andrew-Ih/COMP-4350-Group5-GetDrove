import { describe, expect, it } from "vitest";

import { canShareTrip, carDescription, formatWhen, type SharedTrip, sharedHeadline, sharedStatusLabel, sharedStops } from "./share";

const at = (hours: number, minutes: number, dayOffset = 0) => new Date(2026, 11, 7 + dayOffset, hours, minutes).toISOString();
const now = new Date(2026, 11, 7, 7, 30);

const trip = (changes: Partial<SharedTrip> = {}): SharedTrip => ({
  status: "scheduled",
  direction: "to_campus",
  departureAt: at(7, 50),
  driverFirstName: "Andrew",
  vehicle: { make: "Mazda", model: "3", colour: "Black", plate: "GDR418" },
  riderFirstName: "Maya",
  pickupLabel: "Osborne St & River Ave",
  plannedPickupAt: at(8, 2),
  plannedArrivalAt: at(8, 14),
  campusLabel: "University Centre",
  ...changes,
});

describe("share model", () => {
  it("only lets a rider still on a trip that hasn't ended share it", () => {
    expect(canShareTrip("scheduled", "waiting")).toBe(true);
    expect(canShareTrip("in_progress", "picked_up")).toBe(true);
    expect(canShareTrip("completed", "picked_up")).toBe(false);
    expect(canShareTrip("cancelled", "waiting")).toBe(false);
    expect(canShareTrip("in_progress", "no_show")).toBe(false);
    expect(canShareTrip("scheduled", undefined)).toBe(false);
  });

  it("describes the ride for someone outside the app", () => {
    expect(sharedHeadline(trip())).toBe("Maya has a ride to campus");
    expect(sharedHeadline(trip({ status: "in_progress" }))).toBe("Maya's ride to campus is under way");
    expect(sharedHeadline(trip({ direction: "from_campus", status: "completed" }))).toBe("Maya's ride home from campus is complete");
    expect(sharedStatusLabel(trip({ status: "in_progress" }))).toBe("Under way");
    expect(carDescription(trip())).toBe("Black Mazda 3");
    expect(carDescription(trip({ vehicle: null }))).toBeUndefined();
  });

  it("lists the pickup then campus going in, and campus then the drop-off going home", () => {
    expect(sharedStops(trip(), now)).toEqual([
      { eyebrow: "Pickup", label: "Osborne St & River Ave", time: "Around 8:02 AM" },
      { eyebrow: "Arrives at", label: "University Centre", time: "Around 8:14 AM" },
    ]);
    const home = trip({ direction: "from_campus", departureAt: at(17, 0), plannedPickupAt: null });
    expect(sharedStops(home, now)).toEqual([
      { eyebrow: "Leaves from", label: "University Centre", time: "At 5:00 PM" },
      { eyebrow: "Drop-off", label: "Osborne St & River Ave", time: undefined },
    ]);
  });

  it("adds the date for a trip on another day", () => {
    expect(formatWhen(at(8, 2), now)).toBe("8:02 AM");
    expect(formatWhen(at(8, 2, 1), now)).toMatch(/^Tue, Dec 8, 8:02 AM$/);
  });
});
