"use client";

import { useQuery } from "@tanstack/react-query";

import type { LngLat } from "@/shared/map";

import { getWalk } from "../api/tripsApi";

/**
 * The line to draw from the rider to their pickup point (#471): the walk along streets and
 * paths once Routing answers, and a straight line until then or if it can't. Each pair of
 * points is asked for once per visit; the answer never changes.
 */
export function useWalkLine(you: LngLat | undefined, pickup: { lat: number; lng: number } | undefined): LngLat[] | undefined {
  const walk = useQuery({
    queryKey: ["routing", "walk", you?.[0], you?.[1], pickup?.lat, pickup?.lng],
    queryFn: () => getWalk({ lat: you![1], lng: you![0] }, pickup!),
    enabled: Boolean(you && pickup),
    staleTime: Number.POSITIVE_INFINITY,
    retry: false,
  });
  if (!you || !pickup) return undefined;
  if (walk.data) return walk.data.geometry.coordinates as LngLat[];
  return [you, [pickup.lng, pickup.lat]];
}
