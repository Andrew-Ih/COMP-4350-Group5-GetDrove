/**
 * What the lines on a rider's map mean (#465), over the map's top-left corner: their own
 * part of the route, and the driver's part before the pickup or after the drop-off.
 */
export function RouteLegend({ direction }: { direction: "to_campus" | "from_campus" }) {
  return (
    <ul aria-label="Map key" className="absolute top-3 left-3 z-10 space-y-1 rounded-md bg-surface/95 px-3 py-2 text-xs font-semibold shadow-card">
      <li className="flex items-center gap-2">
        <span aria-hidden="true" className="h-1.5 w-6 rounded-full bg-brand" />
        Your ride
      </li>
      <li className="flex items-center gap-2 text-ink-soft">
        <span aria-hidden="true" className="h-1.5 w-6 rounded-full bg-brand-light" />
        {direction === "to_campus" ? "Driver, before your pickup" : "Driver, after your drop-off"}
      </li>
    </ul>
  );
}
