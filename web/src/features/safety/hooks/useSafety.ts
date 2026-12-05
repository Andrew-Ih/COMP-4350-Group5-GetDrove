"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { type ApiError, retryServerErrors } from "@/shared/api";

import { block, getBlocks, report, unblock } from "../api/safetyApi";
import type { BlockedUser, ReportReceipt, ReportRequest } from "../model/safety";

const BLOCKS_KEY = ["blocks"] as const;

/** The people the student has blocked. */
export function useBlocks() {
  return useQuery<BlockedUser[], ApiError>({
    queryKey: BLOCKS_KEY,
    queryFn: async () => (await getBlocks()).items,
    retry: retryServerErrors,
  });
}

/**
 * Blocks someone. Search results and requests change once they're blocked (#174), so
 * trip lists are fetched again too.
 */
export function useBlock() {
  const queryClient = useQueryClient();
  return useMutation<unknown, ApiError, string>({
    mutationFn: block,
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: BLOCKS_KEY });
      void queryClient.invalidateQueries({ queryKey: ["trips"] });
    },
  });
}

/** Unblocks someone. */
export function useUnblock() {
  const queryClient = useQueryClient();
  return useMutation<unknown, ApiError, string>({
    mutationFn: unblock,
    onSettled: () => queryClient.invalidateQueries({ queryKey: BLOCKS_KEY }),
  });
}

/** Sends a report. */
export function useReport() {
  return useMutation<ReportReceipt, ApiError, ReportRequest>({ mutationFn: report });
}
