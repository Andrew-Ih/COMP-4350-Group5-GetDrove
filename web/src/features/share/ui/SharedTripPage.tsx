"use client";

import Link from "next/link";

import type { ApiError } from "@/shared/api";
import { Badge, Button, Card, Eyebrow, Logo, Spinner } from "@/shared/ui";

import { useSharedTrip } from "../hooks/useShare";
import { carDescription, type SharedTrip, sharedHeadline, sharedStatusLabel, sharedStops } from "../model/share";

/**
 * /shared/{token}: what someone outside the app sees from a rider's share link (#80). No
 * login. Only the trip: the driver's first name and car, the rider's pickup or drop-off
 * point, planned times and the status, refreshed every 30 seconds. Once the trip ends or
 * the link expires it says so (#81).
 */
export function SharedTripPage({ token }: { token: string }) {
  const trip = useSharedTrip(token);
  return (
    <main className="min-h-dvh bg-canvas px-4 py-10">
      <Card className="mx-auto max-w-md bg-surface p-6 sm:p-8">
        <Logo className="text-2xl" />
        <div className="mt-6">
          {trip.status === "pending" && (
            <p className="flex items-center gap-3 font-semibold text-ink-soft" role="status">
              <Spinner className="size-5" /> Loading the trip…
            </p>
          )}
          {trip.status === "error" && <SharedTripError error={trip.error} onRetry={() => void trip.refetch()} />}
          {trip.data && <SharedTripDetails trip={trip.data} />}
        </div>
      </Card>
    </main>
  );
}

function SharedTripDetails({ trip }: { trip: SharedTrip }) {
  const car = carDescription(trip);
  const now = new Date();
  return (
    <>
      <Badge variant={trip.status === "in_progress" ? "status" : "neutral"} dot={trip.status === "in_progress"}>
        {sharedStatusLabel(trip)}
      </Badge>
      <div aria-live="polite">
        <h1 className="mt-3 text-3xl leading-tight">{sharedHeadline(trip)}</h1>
      </div>
      <p className="mt-2 text-ink-soft">
        {trip.riderFirstName} shared this so you can follow along. Times are planned, not live.
      </p>

      <dl className="mt-6 space-y-4 rounded-lg border-2 border-line px-4 py-3">
        <div>
          <dt>
            <Eyebrow>Driver</Eyebrow>
          </dt>
          <dd className="text-lg font-bold">{trip.driverFirstName}</dd>
        </div>
        {car && trip.vehicle && (
          <div>
            <dt>
              <Eyebrow>Car</Eyebrow>
            </dt>
            <dd className="text-lg font-bold">
              {car} <span className="font-semibold text-ink-soft">· plate {trip.vehicle.plate}</span>
            </dd>
          </div>
        )}
      </dl>

      <ol aria-label="The ride" className="mt-6 space-y-4">
        {sharedStops(trip, now).map((stop) => (
          <li key={stop.eyebrow}>
            <Eyebrow>{stop.eyebrow}</Eyebrow>
            <p className="text-lg font-bold">{stop.label}</p>
            {stop.time && <p className="text-ink-soft">{stop.time}</p>}
          </li>
        ))}
      </ol>

      <p className="mt-8 text-sm text-ink-soft">
        This page updates on its own and stops working when the trip ends. It never shows anyone&apos;s contact details or
        home address.
      </p>
    </>
  );
}

function SharedTripError({ error, onRetry }: { error: ApiError | null; onRetry: () => void }) {
  if (error?.code === "share_link_expired") {
    return (
      <>
        <h1 className="text-3xl leading-tight">This trip has ended</h1>
        <p className="mt-2 text-ink-soft">Share links stop working once the ride is over, so there&apos;s nothing more to follow.</p>
        <AboutLink />
      </>
    );
  }
  if (error?.code === "share_link_not_found" || error?.code === "invalid_input") {
    return (
      <>
        <h1 className="text-3xl leading-tight">This link doesn&apos;t work</h1>
        <p className="mt-2 text-ink-soft">Check that you copied the whole link, or ask for a new one.</p>
        <AboutLink />
      </>
    );
  }
  return (
    <>
      <h1 className="text-3xl leading-tight">We couldn&apos;t load this trip</h1>
      <p className="mt-2 text-ink-soft">{error?.message}</p>
      <Button size="md" fullWidth className="mt-4" onClick={onRetry}>
        Try again
      </Button>
    </>
  );
}

function AboutLink() {
  return (
    <Link href="/" className="mt-6 inline-block font-bold underline underline-offset-2">
      Go to GetDrove
    </Link>
  );
}
