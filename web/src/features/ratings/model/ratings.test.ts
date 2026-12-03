import { describe, expect, it } from "vitest";

import { ApiError } from "@/shared/api";

import { forTrip, type PendingRating, rateErrorMessage, rateQuestion, starLabel, tripLine } from "./ratings";

const andrew: PendingRating = {
  tripId: "t1",
  departureAt: "2026-12-01T13:50:00Z",
  direction: "to_campus",
  rateeId: "u1",
  rateeFirstName: "Andrew",
  rateeRole: "driver",
  closesAt: "2026-12-08T13:50:00Z",
};
const liam: PendingRating = { ...andrew, tripId: "t2", rateeId: "u2", rateeFirstName: "Liam", rateeRole: "rider", direction: "from_campus" };

const refused = (code: string) => new ApiError({ type: "about:blank", title: "No", status: 409, detail: "Server detail", instance: "/ratings", code, requestId: "r" });

describe("ratings", () => {
  it("names each number of stars", () => {
    expect([1, 2, 3, 4, 5].map(starLabel)).toEqual(["Poor", "Not great", "Okay", "Great", "Excellent"]);
    expect(starLabel(0)).toBe("");
  });

  it("asks about the driver or the rider", () => {
    expect(rateQuestion(andrew)).toBe("How was your ride with Andrew?");
    expect(rateQuestion(liam)).toBe("How was Liam as a rider?");
  });

  it("describes the trip by day and direction", () => {
    expect(tripLine(andrew)).toMatch(/^Tue, Dec 1 · To campus$/);
    expect(tripLine(liam)).toMatch(/ · From campus$/);
  });

  it("keeps one trip's people, or everyone", () => {
    expect(forTrip([andrew, liam], "t2")).toEqual([liam]);
    expect(forTrip([andrew, liam], undefined)).toEqual([andrew, liam]);
  });

  it("explains a refused rating", () => {
    expect(rateErrorMessage(refused("already_rated"), andrew)).toBe("You've already rated Andrew for this trip.");
    expect(rateErrorMessage(refused("rating_closed"), andrew)).toMatch(/7 days/);
    expect(rateErrorMessage(refused("something_else"), andrew)).toBe("Server detail");
  });
});
