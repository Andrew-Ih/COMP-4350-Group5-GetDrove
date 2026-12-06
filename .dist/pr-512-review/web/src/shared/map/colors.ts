/**
 * Map colours. MapLibre needs plain colour values, so these mirror the tokens in
 * src/app/globals.css: change both together.
 */
export const mapColors = {
  // Warm land, clear blue water, yellow-green parks and amber highways: all lighter and
  // softer than the routes, so the dark green route is always the strongest line.
  land: "#f3f1ea",
  residential: "#ece9df",
  building: "#e3ded2",
  buildingOutline: "#d5cfc1",
  water: "#a9d3ea",
  park: "#d3e8c6",
  road: "#ffffff",
  highway: "#fde5a8",
  highwayCasing: "#e6c475",
  label: "#7a7f79",
  brand: "#0e7c3a",
  brandLight: "#93c4a6",
  brandSoft: "#dce6de",
  ink: "#111111",
  otherRoute: "#b9bbb7",
} as const;
