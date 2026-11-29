"use client";

import { keepPreviousData, useInfiniteQuery, useQuery } from "@tanstack/react-query";

import { type ApiError, retryServerErrors } from "@/shared/api";

import { getEarnings, getEarningsTrips } from "../api/earningsApi";
import type { Earnings, EarningsTrips, Period } from "../model/earnings";

/** The driver's totals for the period. Switching periods keeps the old numbers up until the new ones arrive. */
export function useEarnings(period: Period) {
  return useQuery<Earnings, ApiError>({
    queryKey: ["payments", "earnings", period],
    queryFn: () => getEarnings(period),
    retry: retryServerErrors,
    placeholderData: keepPreviousData,
  });
}

/** The completed trips for the period, a page at a time ("Show more"). */
export function useEarningsTrips(period: Period) {
  return useInfiniteQuery<EarningsTrips, ApiError>({
    queryKey: ["payments", "earnings", "trips", period],
    queryFn: ({ pageParam }) => getEarningsTrips(period, pageParam as string | undefined),
    initialPageParam: undefined,
    getNextPageParam: (last) => last.nextCursor ?? undefined,
    retry: retryServerErrors,
  });
}
