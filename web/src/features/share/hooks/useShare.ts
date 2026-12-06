"use client";

import { useMutation, useQuery } from "@tanstack/react-query";

import { type ApiError, retryServerErrors } from "@/shared/api";

import { getSharedTrip, shareTrip } from "../api/shareApi";
import { SHARED_TRIP_REFRESH_MS, type ShareLink, type SharedTrip } from "../model/share";

/** Makes a share link for the rider's trip. Each call gives a new link. */
export function useShareTrip(tripId: string) {
  return useMutation<ShareLink, ApiError, void>({ mutationFn: () => shareTrip(tripId) });
}

/**
 * The trip behind a share link, refreshed every 30 seconds so its status follows the trip.
 * It stops refreshing once the link stops working (404 or 410).
 */
export function useSharedTrip(token: string) {
  return useQuery<SharedTrip, ApiError>({
    queryKey: ["shared-trip", token],
    queryFn: () => getSharedTrip(token),
    retry: retryServerErrors,
    refetchInterval: (query) => (query.state.error ? false : SHARED_TRIP_REFRESH_MS),
  });
}
