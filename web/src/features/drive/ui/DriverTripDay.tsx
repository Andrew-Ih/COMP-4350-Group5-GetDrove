"use client";

import { Check, Flag, Play, UserX } from "lucide-react";
import Link from "next/link";
import { type ReactNode, useEffect, useMemo, useState } from "react";

import { useCurrentUser } from "@/features/auth";
import { TripChatLink } from "@/features/chat";
import { RatePrompt } from "@/features/ratings";
import { ReportOrBlock } from "@/features/safety";
import type { ApiError } from "@/shared/api";
import { cn } from "@/shared/lib/cn";
import { CAMPUS, type LngLat, type MapMarker, type MapRoute, MapView } from "@/shared/map";
import { AppHeader, Badge, Button, buttonStyles, MapLayout, PrivacyNote, Spinner } from "@/shared/ui";

import { type TripDayAction, useTripDay, useTripDayAction } from "../hooks/useTripDay";
import { useDriverRoute, useTripRequests } from "../hooks/useTripRequests";
import { formatClock, formatDay } from "../model/postTrip";
import { tripRequestsHref } from "../model/requests";
import {
  actionError,
  allMarked,
  canStart,
  outcomeLine,
  passengerStatusLine,
  plannedLine,
  startHint,
  statusLabel,
  type TripDay,
  type TripDayPassenger,
  waitingCount,
} from "../model/tripDay";

/** How often the page re-checks whether the trip can be started yet. */
const CLOCK_TICK_MS = 30_000;

/**
 * The driver's screen on the day of a trip (#157): start it from 30 minutes before
 * departure, mark each rider picked up or a no-show in pickup order, then complete it.
 * Completing is what charges the riders who came (#71), so it needs every rider marked.
 * The page refreshes every 15 seconds; times are planned, not live tracking (#159).
 */
export function DriverTripDay({ tripId }: { tripId: string }) {
  const me = useCurrentUser();
  const day = useTripDay(tripId);
  const act = useTripDayAction(tripId);
  const requests = useTripRequests(tripId);
  const route = useDriverRoute(tripId, day.isSuccess);
  const now = useNow();
  const [pendingAction, setPendingAction] = useState<string | null>(null);

  const run = (key: string, action: TripDayAction) => {
    setPendingAction(key);
    act.mutate(action, { onSettled: () => setPendingAction(null) });
  };

  const markers = useMemo<MapMarker[]>(() => {
    const list: MapMarker[] = [{ id: "campus", lngLat: CAMPUS, kind: "campus", label: day.data?.campusLabel ?? "University Centre" }];
    const byRequest = new Map((requests.data ?? []).map((r) => [r.id, r]));
    for (const p of day.data?.passengers ?? []) {
      const request = byRequest.get(p.requestId);
      if (!request) continue;
      list.push({
        id: `rider-${p.requestId}`,
        lngLat: [request.pickup.lng, request.pickup.lat],
        kind: p.status === "waiting" ? "stop" : p.status === "no_show" ? "missed" : "accepted",
        label: `${p.pickupOrder ?? "·"}. ${p.firstName}${p.status === "no_show" ? " · No-show" : ""}`,
      });
    }
    return list;
  }, [day.data, requests.data]);

  const routes = useMemo<MapRoute[]>(
    () => (route.data ? [{ id: "trip", coordinates: route.data.geometry.coordinates.map(([lng, lat]) => [lng, lat] as LngLat), style: "primary" }] : []),
    [route.data],
  );
  const fitTo = useMemo(
    () => (markers.length > 1 ? { key: `${tripId}:${markers.length}`, points: markers.map((m) => m.lngLat) } : undefined),
    [tripId, markers],
  );

  return (
    <>
      <AppHeader userName={me.data?.firstName ?? ""} isAdmin={me.data?.roles.includes("admin") ?? false} />
      <MapLayout
        map={<MapView routes={routes} markers={markers} fitTo={fitTo} />}
        panel={
          <>
            {day.status === "pending" && (
              <p className="mt-10 flex items-center justify-center gap-3 font-semibold text-ink-soft" role="status">
                <Spinner className="size-5" /> Loading your trip…
              </p>
            )}
            {day.status === "error" && <LoadError error={day.error} tripId={tripId} onRetry={() => void day.refetch()} />}
            {day.data && day.data.viewerRole !== "driver" && (
              <Message title="This is the driver's page">
                <p>Only the trip&apos;s driver can start it and mark riders.</p>
              </Message>
            )}
            {day.data?.viewerRole === "driver" && (
              <DayPanel
                day={day.data}
                now={now}
                busy={act.isPending}
                pendingAction={pendingAction}
                error={act.error ? actionError(act.error.code, day.data) : null}
                onAction={run}
              />
            )}
            <PrivacyNote className="mt-8">You see each rider&apos;s pickup point, never their home address.</PrivacyNote>
          </>
        }
      />
    </>
  );
}

/** The current time, updated every 30 seconds, so Start turns on by itself. */
function useNow(): Date {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), CLOCK_TICK_MS);
    return () => clearInterval(id);
  }, []);
  return now;
}

type DayPanelProps = {
  day: TripDay;
  now: Date;
  busy: boolean;
  pendingAction: string | null;
  error: string | null;
  onAction: (key: string, action: TripDayAction) => void;
};

function DayPanel({ day, now, busy, pendingAction, error, onAction }: DayPanelProps) {
  const [confirmComplete, setConfirmComplete] = useState(false);
  const startable = canStart(day, now);
  const left = waitingCount(day);
  return (
    <>
      <div className="rounded-lg bg-ink px-6 py-5 text-white">
        <Badge variant={day.status === "in_progress" ? "solid" : "neutral"} dot={day.status === "in_progress"}>
          {statusLabel(day)}
        </Badge>
        <p className="mt-3 text-sm font-semibold text-white/80">
          {formatDay(day.departureAt)} · Departs {formatClock(day.departureAt)}
        </p>
        <h1 className="mt-1 text-2xl leading-tight">
          {day.direction === "to_campus" ? `To ${day.campusLabel}` : `From ${day.campusLabel}`}
        </h1>
        <p className="mt-2 text-white/80">
          {day.passengerCount} {day.passengerCount === 1 ? "rider" : "riders"}
          {day.plannedArrivalAt && ` · Arrive ${formatClock(day.plannedArrivalAt)}`}
        </p>
      </div>

      {error && (
        <p role="alert" className="mt-4 text-sm font-semibold text-ink">
          {error}
        </p>
      )}

      {day.status === "scheduled" && (
        <div className="mt-5 space-y-2">
          <Button fullWidth disabled={!startable || busy} loading={pendingAction === "start"} onClick={() => onAction("start", { kind: "start" })}>
            <Play aria-hidden="true" className="size-5" /> Start trip
          </Button>
          {!startable && <p className="text-sm text-ink-soft">{startHint(day, now)}</p>}
        </div>
      )}

      <h2 className="mt-8 text-xl">{day.direction === "to_campus" ? "Pickups" : "Drop-offs"}</h2>
      {day.passengers.length === 0 ? (
        <p className="mt-2 text-ink-soft">No riders on this trip.</p>
      ) : (
        <ol className="mt-3 space-y-3">
          {day.passengers.map((p) => (
            <PassengerRow
              key={p.requestId}
              day={day}
              passenger={p}
              busy={busy}
              pendingAction={pendingAction}
              onAction={onAction}
            />
          ))}
        </ol>
      )}

      {day.status === "in_progress" && (
        <div className="mt-6 space-y-2">
          {confirmComplete ? (
            // Completing charges the riders (#71, #155) and can't be undone, so it asks first.
            <div role="group" aria-label="Complete the trip?" className="space-y-3 rounded-lg border-2 border-ink p-4">
              <p className="font-semibold">
                Complete the trip? Riders you picked up are charged their share, and no-shows their full share. This can&apos;t
                be undone.
              </p>
              <div className="grid grid-cols-2 gap-3">
                <Button variant="secondary" size="md" disabled={busy} onClick={() => setConfirmComplete(false)}>
                  Not yet
                </Button>
                <Button
                  variant="dark"
                  size="md"
                  disabled={busy}
                  loading={pendingAction === "complete"}
                  onClick={() => onAction("complete", { kind: "complete" })}
                >
                  Yes, complete
                </Button>
              </div>
            </div>
          ) : (
            <Button fullWidth variant="dark" disabled={!allMarked(day) || busy} onClick={() => setConfirmComplete(true)}>
              <Flag aria-hidden="true" className="size-5" /> Complete trip
            </Button>
          )}
          {left > 0 && (
            <p className="text-sm text-ink-soft">
              Mark {left === 1 ? "the last rider" : `the ${left} riders still waiting`} first. Completing charges the riders who came.
            </p>
          )}
        </div>
      )}

      {day.status === "completed" && (
        <div role="status" className="mt-6 rounded-lg bg-brand-tint px-5 py-4">
          <p className="font-bold text-brand">Trip complete{day.completedAt && ` at ${formatClock(day.completedAt)}`}</p>
          <p className="mt-1 text-ink-soft">{outcomeLine(day)}. Every rider is charged their share, no-shows included.</p>
        </div>
      )}
      {day.status === "completed" && <RatePrompt tripId={day.tripId} className="mt-6" />}

      {day.passengers.length > 0 && <TripChatLink tripId={day.tripId} className="mt-6" />}

      <Link href={tripRequestsHref(day.tripId)} className="mt-6 inline-block font-bold underline underline-offset-2">
        Back to the trip&apos;s requests
      </Link>
    </>
  );
}

type PassengerRowProps = {
  day: TripDay;
  passenger: TripDayPassenger;
  busy: boolean;
  pendingAction: string | null;
  onAction: (key: string, action: TripDayAction) => void;
};

function PassengerRow({ day, passenger: p, busy, pendingAction, onAction }: PassengerRowProps) {
  const [confirmNoShow, setConfirmNoShow] = useState(false);
  const markable = day.status === "in_progress" && p.status === "waiting";
  const key = (action: string) => `${action}:${p.requestId}`;

  return (
    <li aria-label={`Rider ${p.firstName}`} className={cn("rounded-lg border-2 border-line px-4 py-3", p.status !== "waiting" && "bg-surface-muted")}>
      <div className="flex items-start gap-3">
        <span className="mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-full bg-ink text-sm font-bold text-white">
          {p.pickupOrder ?? "·"}
        </span>
        <div className="min-w-0 flex-1">
          <p className="font-bold">{p.firstName}</p>
          <p className="text-sm text-ink-soft">
            {plannedLine(day, p)} · {p.pickupLabel}
          </p>
        </div>
        <div className="flex shrink-0 flex-col items-end justify-between gap-1 self-stretch">
          <span className={cn("text-sm font-semibold", p.status === "no_show" ? "text-ink" : "text-ink-soft")}>{passengerStatusLine(p)}</span>
          <ReportOrBlock userId={p.riderId} firstName={p.firstName} role="rider" tripId={day.tripId} look="compact" />
        </div>
      </div>

      {markable && !confirmNoShow && (
        <div className="mt-3 grid grid-cols-2 gap-3">
          <Button variant="secondary" size="md" disabled={busy} onClick={() => setConfirmNoShow(true)} aria-label={`${p.firstName} didn't come`}>
            <UserX aria-hidden="true" className="size-4" /> No-show
          </Button>
          <Button
            size="md"
            disabled={busy}
            loading={pendingAction === key("picked_up")}
            onClick={() => onAction(key("picked_up"), { kind: "mark", requestId: p.requestId, action: "picked_up" })}
            aria-label={`Picked up ${p.firstName}`}
          >
            <Check aria-hidden="true" className="size-4" /> Picked up
          </Button>
        </div>
      )}

      {markable && confirmNoShow && (
        <div className="mt-3 space-y-3">
          <p className="text-sm text-ink">Mark {p.firstName} as a no-show? They&apos;re charged their share and it counts on their record.</p>
          <div className="grid grid-cols-2 gap-3">
            <Button variant="secondary" size="md" disabled={busy} onClick={() => setConfirmNoShow(false)}>
              Back
            </Button>
            <Button
              variant="dark"
              size="md"
              disabled={busy}
              loading={pendingAction === key("no_show")}
              onClick={() => onAction(key("no_show"), { kind: "mark", requestId: p.requestId, action: "no_show" })}
            >
              Yes, no-show
            </Button>
          </div>
        </div>
      )}
    </li>
  );
}

function LoadError({ error, tripId, onRetry }: { error: ApiError | null; tripId: string; onRetry: () => void }) {
  const code = error?.code;
  if (code === "not_on_trip" || code === "not_trip_driver") {
    return (
      <Message title="This isn't your trip">
        <p>Only the trip&apos;s driver and its riders can see it on the day.</p>
      </Message>
    );
  }
  if (code === "trip_cancelled") {
    return (
      <Message title="This trip was cancelled">
        <p>Its riders were told and their holds released.</p>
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
      <Link href={tripRequestsHref(tripId)} className="block text-center font-bold underline underline-offset-2">
        Back to the trip
      </Link>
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
