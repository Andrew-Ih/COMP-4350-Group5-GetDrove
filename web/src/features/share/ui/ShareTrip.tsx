"use client";

import { Copy, Share2 } from "lucide-react";
import { useState } from "react";

import { cn } from "@/shared/lib/cn";
import { Button, Card } from "@/shared/ui";

import { useShareTrip } from "../hooks/useShare";
import { formatTime } from "../model/share";

type Copied = "idle" | "copied" | "failed";

/**
 * "Share your trip" on the rider's trip day (#78): makes a link someone outside the app can
 * open without an account. It shows the driver's first name, the car, the pickup point,
 * planned times and the trip's status, never contact details or addresses, and stops
 * working when the trip ends.
 */
export function ShareTrip({ tripId, className }: { tripId: string; className?: string }) {
  const share = useShareTrip(tripId);
  const [copied, setCopied] = useState<Copied>("idle");
  const link = share.data;
  const canUseShareSheet = typeof navigator !== "undefined" && typeof navigator.share === "function";

  async function copy(url: string) {
    try {
      await navigator.clipboard.writeText(url);
      setCopied("copied");
    } catch {
      setCopied("failed");
    }
  }

  async function openShareSheet(url: string) {
    try {
      await navigator.share({ title: "My GetDrove trip", text: "Follow my ride with GetDrove", url });
    } catch {
      // Closing the share sheet rejects too; the link is still on screen to copy.
    }
  }

  if (!link) {
    return (
      <div className={className}>
        <Button variant="secondary" size="md" fullWidth onClick={() => share.mutate()} disabled={share.isPending}>
          <Share2 aria-hidden="true" className="size-5" /> {share.isPending ? "Making a link…" : "Share your trip"}
        </Button>
        {share.error ? (
          <p role="alert" className="mt-2 font-semibold">
            {share.error.code === "trip_not_shareable"
              ? "This trip has ended, so it can't be shared."
              : share.error.code === "not_accepted_rider"
                ? "Only riders with a seat on this trip can share it."
                : "We couldn't make a link. Try again."}
          </p>
        ) : (
          <p className="mt-2 text-sm text-ink-soft">
            Send someone a link to follow your ride. They see your driver, the car and your pickup, not your address.
          </p>
        )}
      </div>
    );
  }

  return (
    <Card variant="muted" className={cn("space-y-3", className)}>
      <h2 className="text-lg font-bold">Share your trip</h2>
      <label className="block">
        <span className="text-sm font-semibold">Link to your trip</span>
        <input
          readOnly
          value={link.url}
          onFocus={(event) => event.currentTarget.select()}
          className="mt-1 w-full rounded-md border-2 border-line bg-surface px-3 py-2 font-mono text-sm"
        />
      </label>
      <div className="flex gap-2">
        <Button size="md" fullWidth onClick={() => void copy(link.url)}>
          <Copy aria-hidden="true" className="size-5" /> Copy link
        </Button>
        {canUseShareSheet && (
          <Button variant="secondary" size="md" fullWidth onClick={() => void openShareSheet(link.url)}>
            <Share2 aria-hidden="true" className="size-5" /> Share…
          </Button>
        )}
      </div>
      <p role="status" className="text-sm font-semibold empty:hidden">
        {copied === "copied" ? "Link copied" : copied === "failed" ? "Couldn't copy. Select the link and copy it yourself." : ""}
      </p>
      <p className="text-sm text-ink-soft">
        Anyone with the link can see your trip until it ends (at the latest {formatTime(link.expiresAt)}). No account needed.
      </p>
    </Card>
  );
}
