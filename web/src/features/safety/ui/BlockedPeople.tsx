"use client";

import { Ban } from "lucide-react";
import { useState } from "react";

import { useCurrentUser } from "@/features/auth";
import { AppHeader, Avatar, Button, Card, PrivacyNote, Spinner } from "@/shared/ui";

import { useBlocks, useUnblock } from "../hooks/useSafety";
import { blockedOn } from "../model/safety";

/**
 * /account/blocked (#175): the people the student has blocked, most recent first, each
 * with Unblock. Blocking happens from a trip screen (Report or block).
 */
export function BlockedPeople() {
  const me = useCurrentUser();
  const blocks = useBlocks();
  const unblock = useUnblock();
  const [unblocked, setUnblocked] = useState<string>();

  return (
    <>
      <AppHeader userName={me.data?.firstName ?? ""} isAdmin={me.data?.roles.includes("admin") ?? false} />
      <main className="mx-auto max-w-xl px-5 py-8 md:py-12">
        <h1 className="text-3xl">Blocked people</h1>
        <p className="mt-2 text-ink-soft">
          You don&apos;t see their trips and they don&apos;t see yours, and neither of you can request a seat on the
          other&apos;s. They aren&apos;t told.
        </p>

        <p role="status" className="mt-4 font-semibold empty:hidden">
          {unblocked ? `${unblocked} is unblocked.` : ""}
        </p>

        {blocks.status === "pending" && (
          <p className="mt-8 flex items-center gap-3 font-semibold text-ink-soft">
            <Spinner className="size-5" /> Loading…
          </p>
        )}
        {blocks.status === "error" && (
          <Card className="mt-6">
            <p className="font-bold">We couldn&apos;t load the people you&apos;ve blocked.</p>
            <Button size="md" className="mt-4" onClick={() => void blocks.refetch()}>
              Try again
            </Button>
          </Card>
        )}
        {blocks.data?.length === 0 && (
          <Card variant="muted" className="mt-6 flex items-center gap-3">
            <Ban aria-hidden="true" className="size-5 shrink-0 text-ink-soft" />
            <p>You haven&apos;t blocked anyone. You can block someone from a trip with them, under Report or block.</p>
          </Card>
        )}
        {blocks.data && blocks.data.length > 0 && (
          <ul aria-label="Blocked people" className="mt-6 divide-y divide-line rounded-lg border-2 border-line">
            {blocks.data.map((person) => (
              <li key={person.userId} className="flex items-center gap-3 px-4 py-3">
                <Avatar name={person.firstName} size="sm" tone="soft" />
                <div className="min-w-0 flex-1">
                  <p className="font-bold">{person.firstName}</p>
                  <p className="text-sm text-ink-soft">{blockedOn(person.blockedAt)}</p>
                </div>
                <Button
                  variant="secondary"
                  size="sm"
                  aria-label={`Unblock ${person.firstName}`}
                  disabled={unblock.isPending}
                  loading={unblock.isPending && unblock.variables === person.userId}
                  onClick={() => unblock.mutate(person.userId, { onSuccess: () => setUnblocked(person.firstName) })}
                >
                  Unblock
                </Button>
              </li>
            ))}
          </ul>
        )}
        {unblock.isError && (
          <p role="alert" className="mt-3 text-sm font-semibold text-danger">
            We couldn&apos;t unblock them. Try again.
          </p>
        )}

        <PrivacyNote className="mt-8">Unblocking someone doesn&apos;t tell them either.</PrivacyNote>
      </main>
    </>
  );
}
