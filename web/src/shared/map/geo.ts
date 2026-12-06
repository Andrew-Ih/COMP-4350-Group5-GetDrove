/** [longitude, latitude], the order MapLibre and GeoJSON use. */
export type LngLat = [number, number];

/** University Centre, Fort Garry campus. Matches CAMPUS in the Trips service. */
export const CAMPUS: LngLat = [-97.1366, 49.8075];

/** A view that shows most of Winnipeg south of downtown, campus included. */
export const WINNIPEG_VIEW = { longitude: -97.145, latitude: 49.845, zoom: 12 } as const;

const EARTH_RADIUS_METERS = 6_371_000;

/**
 * A circle as a closed polygon ring, for drawing "your area". MapLibre has no
 * geographic circle, so this approximates one with `steps` points.
 */
export function circlePolygon(center: LngLat, radiusMeters: number, steps = 64): LngLat[] {
  const [lng, lat] = center;
  const latRad = (lat * Math.PI) / 180;
  const dLat = (radiusMeters / EARTH_RADIUS_METERS) * (180 / Math.PI);
  const dLng = dLat / Math.cos(latRad);

  const ring: LngLat[] = [];
  for (let i = 0; i < steps; i++) {
    const angle = (i / steps) * 2 * Math.PI;
    ring.push([lng + dLng * Math.cos(angle), lat + dLat * Math.sin(angle)]);
  }
  ring.push(ring[0]!);
  return ring;
}

/** The smallest box containing every point: [[west, south], [east, north]]. */
export function boundsOf(points: LngLat[]): [LngLat, LngLat] {
  if (points.length === 0) {
    throw new Error("boundsOf needs at least one point");
  }
  const lngs = points.map((p) => p[0]);
  const lats = points.map((p) => p[1]);
  return [
    [Math.min(...lngs), Math.min(...lats)],
    [Math.max(...lngs), Math.max(...lats)],
  ];
}

/**
 * Splits a route where it passes closest to `point`, e.g. a rider's pickup: the part
 * before and the part after, both including the closest point so they join up. Distances
 * are planar with longitude scaled for latitude, which is plenty within a city.
 */
export function splitRouteAt(route: LngLat[], point: LngLat): { before: LngLat[]; after: LngLat[] } {
  if (route.length < 2) return { before: [], after: route };
  const scale = Math.cos((point[1] * Math.PI) / 180);
  let best = { index: 0, t: 0, distance: Infinity };
  for (let i = 0; i < route.length - 1; i++) {
    const [ax, ay] = [route[i]![0] * scale, route[i]![1]];
    const [bx, by] = [route[i + 1]![0] * scale, route[i + 1]![1]];
    const [px, py] = [point[0] * scale, point[1]];
    const lengthSquared = (bx - ax) ** 2 + (by - ay) ** 2;
    const t = lengthSquared === 0 ? 0 : Math.max(0, Math.min(1, ((px - ax) * (bx - ax) + (py - ay) * (by - ay)) / lengthSquared));
    const distance = (ax + t * (bx - ax) - px) ** 2 + (ay + t * (by - ay) - py) ** 2;
    if (distance < best.distance) best = { index: i, t, distance };
  }
  const a = route[best.index]!;
  const b = route[best.index + 1]!;
  const closest: LngLat = [a[0] + best.t * (b[0] - a[0]), a[1] + best.t * (b[1] - a[1])];
  return { before: [...route.slice(0, best.index + 1), closest], after: [closest, ...route.slice(best.index + 1)] };
}
