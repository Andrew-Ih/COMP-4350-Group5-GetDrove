"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { type ApiError, retryServerErrors } from "@/shared/api";

import { completeTrip, getTripDay, markPassenger, startTrip } from "../api/tripDayApi";
import type { PassengerAction, TripDay } from "../model/tripDay";

const dayKey = (tripId: string) => ["trips", "day", tripId] as const;

/** How often the trip day is fetched again while it's open: there's no live tracking. */
export const TRIP_DAY_REFRESH_MS = 15_000;

/** The trip on its day. Fetched again every 15 seconds until it's completed. */
export function useTripDay(tripId: string) {
  return useQuery<TripDay, ApiError>({
    queryKey: dayKey(tripId),
    queryFn: () => getTripDay(tripId),
    retry: retryServerErrors,
    refetchInterval: (query) => (query.state.data?.status === "completed" ? false : TRIP_DAY_REFRESH_MS),
  });
}

export type TripDayAction =
  | { kind: "start" }
  | { kind: "complete" }
  | { kind: "mark"; requestId: string; action: PassengerAction };

/**
 * Starts the trip, marks a rider, or completes it. Every action answers with the updated
 * trip day, which replaces the cached one. After a refusal (e.g. a rider already marked on
 * another device) the day is fetched again, since it has changed.
 */
export function useTripDayAction(tripId: string) {
  const queryClient = useQueryClient();
  return useMutation<TripDay, ApiError, TripDayAction>({
    mutationFn: (action) => {
      if (action.kind === "start") return startTrip(tripId);
      if (action.kind === "complete") return completeTrip(tripId);
      return markPassenger(tripId, action.requestId, action.action);
    },
    // A poll still on its way would otherwise land after the action's answer and put the
    // old trip day back on screen until the next poll.
    onMutate: () => queryClient.cancelQueries({ queryKey: dayKey(tripId) }),
    onSuccess: (day) => queryClient.setQueryData(dayKey(tripId), day),
    onError: () => void queryClient.invalidateQueries({ queryKey: dayKey(tripId) }),
  });
}
