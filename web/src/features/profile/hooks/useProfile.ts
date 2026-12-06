"use client";

import { useQuery } from "@tanstack/react-query";

import { type ApiError, retryServerErrors } from "@/shared/api";

import { getPublicProfile } from "../api/profileApi";
import type { PublicProfile } from "../model/profile";

/** The student's own public profile, as others see it. Fetched fresh each visit. */
export function useOwnProfile(userId: string | undefined) {
  return useQuery<PublicProfile, ApiError>({
    queryKey: ["accounts", "profile", userId],
    queryFn: () => getPublicProfile(userId!),
    enabled: Boolean(userId),
    refetchOnMount: "always",
    retry: retryServerErrors,
  });
}
