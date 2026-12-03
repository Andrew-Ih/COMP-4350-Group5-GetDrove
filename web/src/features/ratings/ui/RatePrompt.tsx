"use client";

import { Star } from "lucide-react";
import { useEffect, useRef, useState } from "react";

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
 *
 * When the dialog closes, keyboard focus goes back to the Rate button that opened it. After
 * a rating is sent that person leaves the list, so it goes to the card's heading instead, or
 * the page's heading if no one is left to rate.
 */
export function RatePrompt({ tripId, className }: { tripId?: string; className?: string }) {
  const pending = usePendingRatings();
  const [rating, setRating] = useState<PendingRating>();
  const items = forTrip(pending.data ?? [], tripId);
  const opener = useRef<HTMLElement | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const rated = useRef(false);
  const wasOpen = useRef(false);

  useEffect(() => {
    if (rating) {
      wasOpen.current = true;
      return;
    }
    if (!wasOpen.current) return;
    wasOpen.current = false;
    const button = !rated.current && opener.current?.isConnected ? opener.current : null;
    const card = heading.current?.isConnected ? heading.current : null;
    const page = document.querySelector<HTMLElement>("h1");
    if (!button && !card && page && !page.hasAttribute("tabindex")) page.setAttribute("tabindex", "-1");
    (button ?? card ?? page)?.focus();
  }, [rating]);

  // The sheet stays open after the last rating, for its thank-you.
  if (items.length === 0 && !rating) return null;

  return (
    <>
      {items.length > 0 && (
        <section aria-labelledby="rate-heading" className={cn("rounded-lg border-2 border-line p-5", className)}>
          <h2 ref={heading} id="rate-heading" tabIndex={-1} className="flex items-center gap-2 text-xl font-extrabold outline-none">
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
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={(event) => {
                    opener.current = event.currentTarget;
                    rated.current = false;
                    setRating(item);
                  }}
                  aria-label={`Rate ${item.rateeFirstName}`}
                >
                  Rate
                </Button>
              </li>
            ))}
          </ul>
        </section>
      )}
      <RateSheet pending={rating} onClose={() => setRating(undefined)} onRated={() => (rated.current = true)} />
    </>
  );
}
