import type { LngLat } from "./geo";

export type MapRoute = {
  id: string;
  coordinates: LngLat[];
  /**
   * primary: the selected or driver's route (green) · light: the rest of a route (light green)
   * · other: other trips (grey) · hidden: a part riders can't see (dashed) · walk: a walk to a pickup (dotted)
   */
  style: "primary" | "light" | "other" | "hidden" | "walk";
};

export type MapMarker = {
  id: string;
  lngLat: LngLat;
  /**
   * accepted: an accepted rider's pickup on the driver's route (green, with a tick).
   * missed: a rider who didn't show up (grey, with a cross).
   */
  kind: "pickup" | "campus" | "you" | "stop" | "accepted" | "missed";
  /** Short text shown next to the marker, e.g. "Jordan 8:01". */
  label?: string;
};

export type MapViewProps = {
  routes?: MapRoute[];
  markers?: MapMarker[];
  /** The rider's or driver's private area, drawn as a dashed green circle. */
  area?: { center: LngLat; radiusMeters: number };
  /** Space in pixels kept around everything when the map zooms to fit it. */
  fitPadding?: number;
  /**
   * Where the map starts, instead of zooming to fit what it shows. Without it (and without
   * `fitTo`), the map zooms once to fit its routes, markers and area when it loads.
   */
  initialView?: { longitude: number; latitude: number; zoom: number };
  /**
   * The points to keep in view. The map zooms to fit them when it loads and whenever `key`
   * changes (e.g. new search results), and otherwise stays where it is, so choosing a trip
   * or a route loading doesn't move it.
   */
  fitTo?: { key: string; points: LngLat[] };
  /** Moves the map to this point whenever it changes (e.g. after "use my location"). */
  focus?: LngLat;
  /** Called with the point the user tapped or clicked. Makes the map show a pointer. */
  onPick?: (point: LngLat) => void;
  /** Replaces what the locate button does (by default it only moves the map). */
  onLocate?: () => void;
  className?: string;
};
