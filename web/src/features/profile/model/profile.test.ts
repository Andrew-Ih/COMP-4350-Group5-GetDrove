import { describe, expect, it } from "vitest";

import { countLabel, lateCancellationNote, noShowNote, type PublicProfile, ratingLine } from "./profile";

const maya: PublicProfile = {
  id: "1",
  firstName: "Maya",
  rating: 4.7,
  ratingCount: 9,
  tripCount: 14,
  isDriver: true,
  vehicle: { make: "Toyota", model: "Corolla", colour: "Blue" },
  noShowCount: 1,
  lateCancellationCount: 0,
};

describe("profile model", () => {
  it("describes the rating", () => {
    expect(ratingLine(maya)).toBe("4.7 from 9 ratings");
    expect(ratingLine({ ...maya, rating: 5, ratingCount: 1 })).toBe("5.0 from 1 rating");
    expect(ratingLine({ ...maya, rating: null, ratingCount: 0 })).toBe("No ratings yet");
  });

  it("counts in words", () => {
    expect(countLabel(1, "no-show", "no-shows")).toBe("1 no-show");
    expect(countLabel(0, "no-show", "no-shows")).toBe("0 no-shows");
  });

  it("explains what the counts mean", () => {
    expect(noShowNote(0)).toMatch(/every pickup/);
    expect(noShowNote(2)).toMatch(/repeat no-shows can stop them being auto-accepted/);
    expect(lateCancellationNote(0)).toMatch(/haven't cancelled/);
    expect(lateCancellationNote(1)).toMatch(/less than an hour before departure/);
  });
});
