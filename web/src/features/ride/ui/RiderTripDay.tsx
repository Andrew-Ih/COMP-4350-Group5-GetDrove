"use client";

import { Star } from "lucide-react";
import Link from "next/link";
import { type ReactNode, useMemo } from "react";

import { useCurrentUser } from "@/features/auth";
import { TripChatLink } from "@/features/chat";
import { RatePrompt } from "@/features/ratings";
import { canShareTrip, ShareTrip } from "@/features/share";
import { type TripDay, type TripDayPassenger, useTripDay } from "@/features/drive";
import { ReportOrBlock } from "@/features/safety";
import type { ApiError } from "@/shared/api";
import { cn } from "@/shared/lib/cn";
import { CAMPUS, type LngLat, type MapMarker, type MapRoute, MapView } from "@/shared/map";
import { AppHeader, Avatar, Badge, Button, buttonStyles, Eyebrow, MapLayout, PrivacyNote, Spinner } from "@/shared/ui";

import { useRoute, useSeatRequest } from "../hooks/useTripDetail";
import { riderRoutes, routeCoordinates } from "../model/results";
import { carLine, headline, myEntry, riderStatusLabel, stops } from "../model/riderTripDay";
import { RouteLegend } from "./RouteLegend";

/**
 * The rider's screen on the day of a trip they have a seat on (#162, mockup 07 without the
 * moving car: live tracking is a stretch goal). It shows what to do now, the driver and
 * their car, and the planned pickup and drop-off, from GET /api/trips/{id}/day. It
 * refreshes every 15 seconds, so the status changes when the driver starts the trip,
 * picks the rider up, and completes it. Until it ends, the rider can share it with someone
 * outside the app (#78).
 */
export function RiderTripDay({ tripId }: { tripId: string }) {
  const me = useCurrentUser();
  const day = useTripDay(tripId);
  const mine = day.data ? myEntry(day.data) : undefined;
  // The rider's request has the pickup point's coordinates; the trip day only has its name.
  const request = useSeatRequest(mine?.requestId, undefined);
  const route = useRoute(tripId, day.isSuccess);

  const pickup = request.data?.pickup;
  const markers = useMemo<MapMarker[]>(() => {
    const list: MapMarker[] = [{ id: "campus", lngLat: CAMPUS, kind: "campus", label: day.data?.campusLabel ?? "University Centre" }];
    if (pickup && mine) {
      const kind = mine.status === "picked_up" ? "accepted" : mine.status === "no_show" ? "missed" : "pickup";
      list.push({ id: "pickup", lngLat: [pickup.lng, pickup.lat], kind, label: pickup.label });
    }
    return list;
  }, [day.data?.campusLabel, pickup, mine]);

  // The rider's own part of the route stands out from the driver's (#465).
  const direction = day.data?.direction ?? "to_campus";
  const routes = useMemo<MapRoute[]>(
    () => (route.data ? riderRoutes(routeCoordinates(route.data), pickup && [pickup.lng, pickup.lat], direction) : []),
    [route.data, pickup, direction],
  );
  const fitTo = useMemo(() => {
    if (!pickup) return undefined;
    const points: LngLat[] = [CAMPUS, [pickup.lng, pickup.lat]];
    return { key: `${tripId}:${pickup.lat},${pickup.lng}`, points };
  }, [pickup, tripId]);

  return (
    <>
      <AppHeader userName={me.data?.firstName ?? ""} isAdmin={me.data?.roles.includes("admin") ?? false} />
      <MapLayout
        map={
          <div className="relative h-full">
            <MapView routes={routes} markers={markers} fitTo={fitTo} />
            {routes.length > 1 && <RouteLegend direction={direction} />}
          </div>
        }
        panel={
          <>
            {day.status === "pending" && (
              <p className="mt-10 flex items-center justify-center gap-3 font-semibold text-ink-soft" role="status">
                <Spinner className="size-5" /> Loading your trip…
              </p>
            )}
            {day.status === "error" && <LoadError error={day.error} onRetry={() => void day.refetch()} />}
            {day.data?.viewerRole === "driver" && (
              <Message title="You're driving this trip">
                <Link href={`/drive/trips/${tripId}/day`} className={buttonStyles({ size: "md", fullWidth: true })}>
                  Open the driver&apos;s page
                </Link>
              </Message>
            )}
            {day.data?.viewerRole === "rider" && <DayPanel day={day.data} me={mine} />}
            <PrivacyNote className="mt-8">
              {day.data?.driver.firstName ?? "The driver"} only sees your pickup point, never your address.
            </PrivacyNote>
          </>
        }
      />
    </>
  );
}

function DayPanel({ day, me }: { day: TripDay; me: TripDayPassenger | undefined }) {
  const { title, text } = headline(day, me);
  const car = carLine(day);
  return (
    <>
      <Badge variant={day.status === "in_progress" ? "status" : "neutral"} dot={day.status === "in_progress"}>
        {riderStatusLabel(day)}
      </Badge>
      {/* Read out when the driver starts, picks the rider up or completes the trip. */}
      <div aria-live="polite">
        <h1 className="mt-3 text-3xl leading-tight">{title}</h1>
        <p className={cn("mt-2", me?.status === "no_show" ? "font-semibold text-ink" : "text-ink-soft")}>{text}</p>
      </div>

      <div className="mt-6 flex items-center gap-4 rounded-lg border-2 border-line px-4 py-3">
        <Avatar name={day.driver.firstName} />
        <div className="min-w-0 flex-1">
          <p className="flex items-center gap-1.5 text-lg font-bold">
            {day.driver.firstName}
            {day.driver.rating !== null && (
              <span className="flex items-center gap-1 text-sm font-semibold text-ink-soft">
                <Star aria-hidden="true" className="size-4 fill-ink text-ink" />
                <span>
                  <span className="sr-only">Rated </span>
                  {day.driver.rating.toFixed(1)}
                </span>
              </span>
            )}
          </p>
          {car && <p className="text-ink-soft">{car}</p>}
        </div>
        {day.driver.vehicle && (
          <div aria-label={`Plate ${day.driver.vehicle.plate}`} className="rounded-md border-2 border-ink px-3 py-1 text-center">
            <p className="text-[0.6rem] font-bold tracking-wider text-ink-soft uppercase" aria-hidden="true">
              Manitoba
            </p>
            <p className="text-lg font-extrabold tracking-wide" aria-hidden="true">
              {day.driver.vehicle.plate}
            </p>
          </div>
        )}
      </div>

      <ol aria-label="Your trip" className="mt-6">
        {stops(day, me).map((stop, i, all) => (
          <li key={stop.kind} className="relative flex gap-4 pb-5 last:pb-0">
            <span aria-hidden="true" className="relative flex w-4 shrink-0 justify-center pt-1">
              {stop.kind === "pickup" ? (
                <span className="z-10 block size-4 rounded-full border-4 border-ink bg-white" />
              ) : (
                <span className="z-10 flex size-4 items-center justify-center bg-ink">
                  <span className="size-1.5 bg-white" />
                </span>
              )}
              {i < all.length - 1 && <span className="absolute top-5 bottom-0 w-0.5 bg-brand" />}
            </span>
            <div>
              <Eyebrow>{stop.eyebrow}</Eyebrow>
              <p className="text-lg font-bold">{stop.label}</p>
            </div>
          </li>
        ))}
      </ol>

      {day.status === "completed" && <RatePrompt tripId={day.tripId} className="mt-6" />}

      {canShareTrip(day.status, me?.status) && <ShareTrip tripId={day.tripId} className="mt-6" />}

      <TripChatLink tripId={day.tripId} className="mt-6" />
      <ReportOrBlock userId={day.driver.id} firstName={day.driver.firstName} role="driver" tripId={day.tripId} look="button" className="mt-3" />

      <Link href="/trips" className="mt-8 inline-block font-bold underline underline-offset-2">
        My trips
      </Link>
    </>
  );
}

function LoadError({ error, onRetry }: { error: ApiError | null; onRetry: () => void }) {
  const code = error?.code;
  if (code === "not_on_trip" || code === "not_trip_driver") {
    return (
      <Message title="You don't have a seat on this trip">
        <p>Only the trip&apos;s driver and its accepted riders can see it on the day.</p>
        <Link href="/trips" className={buttonStyles({ size: "md", fullWidth: true })}>
          My trips
        </Link>
      </Message>
    );
  }
  if (code === "trip_cancelled") {
    return (
      <Message title="This trip was cancelled">
        <p>The driver cancelled it. You won&apos;t be charged, and any hold on your card will be released.</p>
        <Link href="/ride" className={buttonStyles({ size: "md", fullWidth: true })}>
          Find another ride
        </Link>
      </Message>
    );
  }
  if (code === "trip_not_found") {
    return (
      <Message title="This trip no longer exists">
        <Link href="/trips" className={buttonStyles({ size: "md", fullWidth: true })}>
          My trips
        </Link>
      </Message>
    );
  }
  return (
    <Message title="We couldn't load your trip">
      <p>{error?.message}</p>
      <Button size="md" fullWidth onClick={onRetry}>
        Try again
      </Button>
    </Message>
  );
}

function Message({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div role="alert" className="mt-8 space-y-4 text-ink-soft">
      <h1 className="text-2xl leading-tight text-ink">{title}</h1>
      {children}
    </div>
  );
}
