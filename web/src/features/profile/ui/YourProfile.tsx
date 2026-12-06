"use client";

import { Star } from "lucide-react";
import type { ReactNode } from "react";

import { useCurrentUser } from "@/features/auth";
import { AppHeader, Avatar, Button, Card, Eyebrow, PrivacyNote, Spinner } from "@/shared/ui";

import { useOwnProfile } from "../hooks/useProfile";
import { countLabel, lateCancellationNote, noShowNote, type PublicProfile, ratingLine } from "../model/profile";

/**
 * /account/profile (#172): the student's own profile as other students see it, so nothing
 * on their record is hidden from them: rating, completed trips, no-shows as a rider and,
 * for drivers, the car and late cancellations (#134).
 */
export function YourProfile() {
  const me = useCurrentUser();
  const profile = useOwnProfile(me.data?.id);

  return (
    <>
      <AppHeader userName={me.data?.firstName ?? ""} isAdmin={me.data?.roles.includes("admin") ?? false} />
      <main className="mx-auto max-w-xl px-5 py-8 md:py-12">
        <h1 className="text-3xl">Your profile</h1>
        <p className="mt-2 text-ink-soft">This is what other students see about you.</p>

        {(profile.status === "pending" || me.status === "pending") && !profile.data && (
          <p className="mt-8 flex items-center gap-3 font-semibold text-ink-soft" role="status">
            <Spinner className="size-5" /> Loading your profile…
          </p>
        )}
        {profile.status === "error" && (
          <Card className="mt-6">
            <p className="font-bold">We couldn&apos;t load your profile.</p>
            <Button size="md" className="mt-4" onClick={() => void profile.refetch()}>
              Try again
            </Button>
          </Card>
        )}
        {profile.data && <ProfileDetails profile={profile.data} />}

        <PrivacyNote className="mt-8">Other students never see your email, your last name or your address.</PrivacyNote>
      </main>
    </>
  );
}

function ProfileDetails({ profile }: { profile: PublicProfile }) {
  return (
    <>
      <div className="mt-6 flex items-center gap-4">
        <Avatar name={profile.firstName} tone="soft" size="lg" />
        <div>
          <p className="text-2xl font-extrabold">{profile.firstName}</p>
          <p className="flex items-center gap-1.5 font-semibold text-ink-soft">
            {profile.rating !== null && (
              <>
                <Star aria-hidden="true" className="size-4 fill-ink text-ink" />
                <span className="sr-only">Rated </span>
              </>
            )}
            {ratingLine(profile)}
          </p>
        </div>
      </div>

      <dl className="mt-6 grid gap-3 sm:grid-cols-2">
        <Stat label="Completed trips" value={String(profile.tripCount)} />
        <Stat label="No-shows as a rider" value={countLabel(profile.noShowCount, "no-show", "no-shows")} note={noShowNote(profile.noShowCount)} />
        {profile.isDriver && (
          <>
            <Stat
              label="Late cancellations"
              value={countLabel(profile.lateCancellationCount, "late cancellation", "late cancellations")}
              note={lateCancellationNote(profile.lateCancellationCount)}
            />
            {profile.vehicle && (
              <Stat
                label="Your car"
                value={`${profile.vehicle.colour} ${profile.vehicle.make} ${profile.vehicle.model}`}
                note="Riders see the plate once they're accepted."
              />
            )}
          </>
        )}
      </dl>
    </>
  );
}

function Stat({ label, value, note }: { label: string; value: string; note?: ReactNode }) {
  return (
    <Card className="p-4">
      <dt>
        <Eyebrow>{label}</Eyebrow>
      </dt>
      <dd className="mt-1 text-xl font-extrabold">{value}</dd>
      {note && <dd className="mt-1 text-sm text-ink-soft">{note}</dd>}
    </Card>
  );
}
