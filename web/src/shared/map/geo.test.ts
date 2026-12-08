import { describe, expect, it } from "vitest";

import { boundsOf, CAMPUS, circlePolygon, type LngLat, splitRouteAt } from "./geo";

describe("circlePolygon", () => {
  it("returns a closed ring", () => {
    const ring = circlePolygon(CAMPUS, 500, 16);
    expect(ring).toHaveLength(17);
    expect(ring[0]).toEqual(ring[16]);
  });

  it("puts every point about the radius away from the centre", () => {
    const [lng, lat] = CAMPUS;
    for (const [x, y] of circlePolygon(CAMPUS, 500, 16)) {
      const dy = (y - lat) * 111_195;
      const dx = (x - lng) * 111_195 * Math.cos((lat * Math.PI) / 180);
      expect(Math.hypot(dx, dy)).toBeCloseTo(500, -1);
    }
  });
});

describe("boundsOf", () => {
  it("finds the south-west and north-east corners", () => {
    expect(
      boundsOf([
        [-97.1, 49.9],
        [-97.2, 49.8],
        [-97.15, 49.85],
      ]),
    ).toEqual([
      [-97.2, 49.8],
      [-97.1, 49.9],
    ]);
  });

  it("rejects an empty list", () => {
    expect(() => boundsOf([])).toThrow();
  });
});

describe("splitRouteAt", () => {
  const route: LngLat[] = [
    [-97.15, 49.89],
    [-97.15, 49.85],
    [-97.14, 49.81],
  ];

  const rounded = (points: LngLat[]) => points.map(([lng, lat]) => [Number(lng.toFixed(6)), Number(lat.toFixed(6))]);

  it("splits at the closest point along the route, so the parts join up", () => {
    const { before, after } = splitRouteAt(route, [-97.149, 49.87]);
    expect(rounded(before)).toEqual([[-97.15, 49.89], [-97.15, 49.87]]);
    expect(rounded(after)).toEqual([[-97.15, 49.87], [-97.15, 49.85], [-97.14, 49.81]]);
  });

  it("puts a point past either end at that end", () => {
    expect(rounded(splitRouteAt(route, [-97.15, 49.95]).before)).toEqual([[-97.15, 49.89], [-97.15, 49.89]]);
    expect(rounded(splitRouteAt(route, [-97.13, 49.79]).after)).toEqual([[-97.14, 49.81], [-97.14, 49.81]]);
  });

  it("leaves a route too short to split whole", () => {
    expect(splitRouteAt([[-97.15, 49.89]], [-97.15, 49.87])).toEqual({ before: [], after: [[-97.15, 49.89]] });
  });
});
