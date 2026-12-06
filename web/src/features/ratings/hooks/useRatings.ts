"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { ApiError } from "@/shared/api";

import { getPendingRatings, rate } from "../api/ratingsApi";
import type { PendingRating, RateRequest, Rating } from "../model/ratings";

const PENDING_KEY = ["ratings", "pending"] as const;

/** The people the student can still rate. Not retried: until Accounts has ratings, it's a 501. */
export function usePendingRatings() {
  return useQuery<PendingRating[], ApiError>({
    queryKey: PENDING_KEY,
    queryFn: async () => (await getPendingRatings()).items,
    refetchOnMount: "always",
    retry: false,
  });
}

/** Sends a rating. Afterwards the person drops off the pending list. */
export function useRate() {
  const queryClient = useQueryClient();
  return useMutation<Rating, ApiError, RateRequest>({
    mutationFn: rate,
    onSettled: () => queryClient.invalidateQueries({ queryKey: PENDING_KEY }),
  });
}
