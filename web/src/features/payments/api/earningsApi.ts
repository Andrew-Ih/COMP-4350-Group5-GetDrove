import { paymentsApi, unwrap } from "@/shared/api";

import { type Period, TRIPS_PAGE_SIZE } from "../model/earnings";

/** GET /api/payments/earnings: the logged-in driver's totals and weeks. */
export function getEarnings(period: Period) {
  return unwrap(paymentsApi.GET("/earnings", { params: { query: { period } } }));
}

/** GET /api/payments/earnings/trips: one row per completed trip, most recent first. */
export function getEarningsTrips(period: Period, cursor?: string) {
  return unwrap(
    paymentsApi.GET("/earnings/trips", {
      params: { query: { period, limit: TRIPS_PAGE_SIZE, ...(cursor && { cursor }) } },
    }),
  );
}
