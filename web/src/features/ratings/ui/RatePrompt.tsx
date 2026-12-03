"use client";

import { Star } from "lucide-react";
import { useState } from "react";

import { cn } from "@/shared/lib/cn";
import { Avatar, Button } from "@/shared/ui";

import { usePendingRatings } from "../hooks/useRatings";
import { forTrip, type PendingRating, pendingKey, rateeRoleLabel, tripLine } from "../model/ratings";
import { RateSheet } from "./RateSheet";

/**
 * "Rate your trip": the people the student can still rate (#169), from GET /ratings/pending,
 * each opening the rating sheet. On My trips it lists everyone; on a finished trip-day page
 * (`tripId`), only that trip's people. Shows nothing when there's no one to rate, or when
 * the list can't be loaded.
 */
export function RatePrompt({ tripId, className }: { tripId?: string; className?: string }) {
  const pending = usePendingRatings();
  const [rating, setRating] = useState<PendingRating>();
  const items = forTrip(pending.data ?? [], tripId);

  // The sheet stays open after the last rating, for its thank-you.
  if (items.length === 0 && !rating) return null;

  return (
    <>
      {items.length > 0 && (
        <section aria-labelledby="rate-heading" className={cn("rounded-lg border-2 border-line p-5", className)}>
          <h2 id="rate-heading" className="flex items-center gap-2 text-xl font-extrabold">
            <Star aria-hidden="true" className="size-5 fill-brand text-brand" /> Rate your trip
          </h2>
          <p className="mt-1 text-ink-soft">Ratings help everyone know who they&apos;re riding with.</p>
          <ul className="mt-4 space-y-3">
            {items.map((item) => (
              <li key={pendingKey(item)} className="flex items-center gap-3">
                <Avatar name={item.rateeFirstName} size="sm" />
                <div className="min-w-0 flex-1">
                  <p className="font-bold">
                    {item.rateeFirstName} <span className="font-normal text-ink-soft">· {rateeRoleLabel(item)}</span>
                  </p>
                  <p className="text-sm text-ink-soft">{tripLine(item)}</p>
                </div>
                <Button size="sm" variant="secondary" onClick={() => setRating(item)} aria-label={`Rate ${item.rateeFirstName}`}>
                  Rate
                </Button>
              </li>
            ))}
          </ul>
        </section>
      )}
      <RateSheet pending={rating} onClose={() => setRating(undefined)} />
    </>
  );
}
