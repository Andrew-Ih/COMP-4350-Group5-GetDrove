"use client";

import { ChevronLeft, ChevronRight } from "lucide-react";
import Link from "next/link";
import { type ReactNode, useState } from "react";

import { useCurrentUser } from "@/features/auth";
import { cn } from "@/shared/lib/cn";
import { AppHeader, Badge, Button, buttonStyles, PrivacyNote, Spinner } from "@/shared/ui";

import { useEarnings, useEarningsTrips } from "../hooks/useEarnings";
import {
  barHeight,
  bestWeek,
  chartWeeks,
  type Earnings,
  type EarningsWeek,
  formatMoney,
  formatWholeDollars,
  isThisWeek,
  pageRange,
  pendingLine,
  type Period,
  periodLine,
  ridersLine,
  totalTitle,
  tripDate,
  tripLine,
  tripsLine,
  weekLabel,
} from "../model/earnings";

const PERIODS: { kind: Period; label: string }[] = [
  { kind: "term", label: "This term" },
  { kind: "all", label: "All time" },
];

/**
 * The driver's earnings (#166, mockup 10): the total for the term or all time, what's
 * pending and what's settled, earnings per week, and the completed trips. Payouts are
 * simulated (#165): no real money moves.
 */
export function EarningsPage() {
  const me = useCurrentUser();
  const [period, setPeriod] = useState<Period>("term");
  const earnings = useEarnings(period);

  return (
    <>
      <AppHeader userName={me.data?.firstName ?? ""} isAdmin={me.data?.roles.includes("admin") ?? false} />
      <main className="mx-auto max-w-6xl px-5 py-8 md:px-8 md:py-12">
        <div className="flex flex-col gap-5 md:flex-row md:items-end md:justify-between">
          <div>
            <h1 className="text-3xl md:text-4xl">Earnings</h1>
            {earnings.data && <p className="mt-1 text-ink-soft">{periodLine(earnings.data.period)}</p>}
          </div>
          <div role="radiogroup" aria-label="Period" className="flex gap-1 rounded-full bg-surface-muted p-1">
            {PERIODS.map((p) => (
              <button
                key={p.kind}
                type="button"
                role="radio"
                aria-checked={period === p.kind}
                onClick={() => setPeriod(p.kind)}
                className={cn(
                  "h-11 flex-1 rounded-full px-5 font-bold transition-colors md:flex-none",
                  period === p.kind ? "bg-ink text-white" : "text-ink-soft hover:text-ink",
                )}
              >
                {p.label}
              </button>
            ))}
          </div>
        </div>

        {earnings.status === "pending" && (
          <p className="mt-16 flex items-center justify-center gap-3 font-semibold text-ink-soft" role="status">
            <Spinner className="size-5" /> Loading your earnings…
          </p>
        )}
        {earnings.status === "error" && (
          <div role="alert" className="mt-10 max-w-md space-y-4 text-ink-soft">
            <h2 className="text-2xl text-ink">We couldn&apos;t load your earnings</h2>
            <p>{earnings.error.message}</p>
            <Button size="md" onClick={() => void earnings.refetch()}>
              Try again
            </Button>
          </div>
        )}
        {earnings.data &&
          (earnings.data.tripCount === 0 ? (
            <Empty period={period} />
          ) : (
            <div className={cn("transition-opacity", earnings.isPlaceholderData && "opacity-60")}>
              <Totals earnings={earnings.data} period={period} />
              <div className="mt-5 grid grid-cols-1 gap-5 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
                <WeekChart weeks={earnings.data.weeks} />
                <Trips key={period} period={period} total={earnings.data.tripCount} />
              </div>
            </div>
          ))}
      </main>
    </>
  );
}

function Totals({ earnings, period }: { earnings: Earnings; period: Period }) {
  return (
    <div className="mt-8 grid gap-5 md:grid-cols-2 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_minmax(0,1fr)]">
      <section className="flex flex-col justify-between gap-4 rounded-xl bg-ink px-7 py-6 text-white md:col-span-2 lg:col-span-1 lg:flex-row lg:items-end">
        <div>
          <h2 className="text-base font-semibold text-white/80">{totalTitle(period)}</h2>
          <p className="mt-1 text-5xl font-extrabold tracking-tight md:text-6xl">{formatMoney(earnings.totalCents)}</p>
        </div>
        <p className="font-semibold text-white/80 lg:text-right">{tripsLine(earnings)}</p>
      </section>
      <section className="rounded-xl border-2 border-line px-6 py-5">
        <h2 className="flex items-center gap-2 text-base font-bold">
          <span aria-hidden="true" className="size-3.5 rounded-[3px] border-2 border-brand" /> Pending
        </h2>
        <p className="mt-2 text-4xl font-extrabold tracking-tight">{formatMoney(earnings.pendingCents)}</p>
        <p className="mt-2 text-ink-soft">{pendingLine(earnings)}</p>
      </section>
      <section className="rounded-xl border-2 border-line px-6 py-5">
        <h2 className="flex items-center gap-2 text-base font-bold">
          <span aria-hidden="true" className="size-3.5 rounded-[3px] bg-brand" /> Settled
        </h2>
        <p className="mt-2 text-4xl font-extrabold tracking-tight">{formatMoney(earnings.settledCents)}</p>
        <p className="mt-2 text-ink-soft">Paid out by the weekly settlement</p>
      </section>
    </div>
  );
}

function WeekChart({ weeks: all }: { weeks: readonly EarningsWeek[] }) {
  const weeks = chartWeeks(all);
  const max = bestWeek(weeks);
  return (
    <section className="rounded-xl border-2 border-line px-6 py-5">
      <div className="flex items-baseline justify-between gap-3">
        <h2 className="text-xl">Earnings per week</h2>
        {max > 0 && <p className="text-sm text-ink-soft">Best week: {formatMoney(max)}</p>}
      </div>
      {weeks.length === 0 ? (
        <p className="mt-4 text-ink-soft">No weeks yet.</p>
      ) : (
        <ol aria-label="Earnings per week" className="mt-6 flex h-64 items-end gap-2 border-b-2 border-ink pt-6 sm:gap-3">
          {weeks.map((week) => {
            const current = isThisWeek(week.weekStart);
            return (
              <li key={week.weekStart} className="relative flex h-full min-w-0 flex-1 flex-col justify-end">
                <span className="sr-only">
                  {weekLabel(week.weekStart)}: {formatMoney(week.amountCents)}
                </span>
                <span aria-hidden="true" className="mb-1 text-center text-xs font-bold">
                  {week.amountCents > 0 ? formatWholeDollars(week.amountCents) : ""}
                </span>
                <span
                  aria-hidden="true"
                  className={cn("block rounded-t-md", current ? "border-2 border-b-0 border-brand bg-brand-tint" : "bg-brand")}
                  style={{ height: `${barHeight(week.amountCents, max)}%` }}
                />
                <span aria-hidden="true" className={cn("absolute top-full inset-x-0 mt-1 text-center text-xs leading-tight", current ? "font-bold" : "text-ink-soft")}>
                  {weekLabel(week.weekStart)}
                </span>
              </li>
            );
          })}
        </ol>
      )}
      <div aria-hidden="true" className="h-10" />
    </section>
  );
}

/**
 * The completed trips, a page at a time with arrows. Pages already seen are kept, so going
 * back doesn't load them again; the next one is fetched with the API's cursor. Rows are
 * numbered from 1 across pages. Remounted (back to page 1) when the period changes.
 */
function Trips({ period, total }: { period: Period; total: number }) {
  const trips = useEarningsTrips(period);
  const [pageIndex, setPageIndex] = useState(0);
  const pages = trips.data?.pages ?? [];
  const items = pages[pageIndex]?.items ?? [];
  // Counted from the pages before, not assumed full, so the numbers always line up.
  const before = pages.slice(0, pageIndex).reduce((count, page) => count + page.items.length, 0);
  const loaded = pageIndex < pages.length;
  const hasNext = pageIndex < pages.length - 1 || Boolean(trips.hasNextPage);

  const next = async () => {
    if (pageIndex === pages.length - 1) {
      const result = await trips.fetchNextPage();
      if (result.isError) return;
    }
    setPageIndex((i) => i + 1);
  };

  return (
    <section aria-labelledby="completed-trips" className="flex flex-col rounded-xl border-2 border-line px-6 py-5">
      <div className="flex items-center justify-between gap-3">
        <h2 id="completed-trips" className="text-xl">
          Completed trips
        </h2>
        {loaded && (
          <nav aria-label="Trip pages" className="flex items-center gap-2">
            <p aria-live="polite" className="text-sm font-semibold text-ink-soft">
              {pageRange(before, items.length, total)}
            </p>
            <PageArrow label="Previous trips" disabled={pageIndex === 0} onClick={() => setPageIndex((i) => i - 1)}>
              <ChevronLeft aria-hidden="true" className="size-5" />
            </PageArrow>
            <PageArrow label="Next trips" disabled={!hasNext} loading={trips.isFetchingNextPage} onClick={() => void next()}>
              <ChevronRight aria-hidden="true" className="size-5" />
            </PageArrow>
          </nav>
        )}
      </div>
      {trips.status === "pending" && (
        <p className="mt-6 flex items-center gap-3 text-ink-soft" role="status">
          <Spinner className="size-5" /> Loading trips…
        </p>
      )}
      {(trips.status === "error" || trips.isFetchNextPageError) && (
        <p role="alert" className="mt-4 font-semibold">
          We couldn&apos;t load your trips.{" "}
          <button type="button" onClick={() => void (trips.isFetchNextPageError ? next() : trips.refetch())} className="underline underline-offset-2">
            Try again
          </button>
        </p>
      )}
      {items.length > 0 && (
        <table className="mt-4 w-full text-left">
          <thead className="sr-only md:not-sr-only">
            <tr className="text-xs font-bold tracking-wider text-ink-soft uppercase">
              <th scope="col" className="w-10 pb-2 font-bold">
                #
              </th>
              <th scope="col" className="pb-2 font-bold">
                Date
              </th>
              <th scope="col" className="hidden pb-2 font-bold md:table-cell">
                Trip
              </th>
              <th scope="col" className="hidden pb-2 font-bold md:table-cell">
                Riders
              </th>
              <th scope="col" className="pb-2 font-bold">
                Status
              </th>
              <th scope="col" className="pb-2 text-right font-bold">
                Earned
              </th>
            </tr>
          </thead>
          <tbody>
            {items.map((trip, i) => (
              <tr key={trip.tripId} className="border-t-2 border-line">
                <td className="py-3 pr-3 text-sm font-semibold text-ink-soft tabular-nums">{before + i + 1}</td>
                <td className="py-3 pr-3">
                  <p className="font-bold">{tripDate(trip)}</p>
                  <p className="text-sm text-ink-soft md:hidden">
                    {tripLine(trip)} · {ridersLine(trip.riderCount)}
                  </p>
                </td>
                <td className="hidden py-3 pr-3 text-ink-soft md:table-cell">{tripLine(trip)}</td>
                <td className="hidden py-3 pr-3 md:table-cell">{trip.riderCount}</td>
                <td className="py-3 pr-3">
                  <Badge variant={trip.status === "pending" ? "outline" : "solid"}>{trip.status === "pending" ? "Pending" : "Settled"}</Badge>
                </td>
                <td className="py-3 text-right font-bold tabular-nums">{formatMoney(trip.amountCents)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <PrivacyNote className="mt-auto pt-5">Trip records list pickup points only. Riders&apos; home addresses are never stored here.</PrivacyNote>
    </section>
  );
}

function PageArrow({
  label,
  disabled,
  loading = false,
  onClick,
  children,
}: {
  label: string;
  disabled: boolean;
  loading?: boolean;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      aria-label={label}
      aria-busy={loading || undefined}
      disabled={disabled || loading}
      onClick={onClick}
      className="flex size-10 items-center justify-center rounded-full border-2 border-line-strong hover:bg-surface-muted disabled:cursor-not-allowed disabled:border-line disabled:text-subtle"
    >
      {loading ? <Spinner className="size-4" /> : children}
    </button>
  );
}

function Empty({ period }: { period: Period }) {
  return (
    <div className="mt-10 max-w-md space-y-4 text-ink-soft">
      <h2 className="text-2xl text-ink">{period === "term" ? "No earnings this term yet" : "No earnings yet"}</h2>
      <p>When riders are charged for a trip you drove, it shows up here with what&apos;s pending and what&apos;s been paid out.</p>
      <Link href="/drive/new" className={buttonStyles({ size: "md" })}>
        Post a trip
      </Link>
    </div>
  );
}
