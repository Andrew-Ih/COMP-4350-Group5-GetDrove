"use client";

import { CircleCheck, Star, X } from "lucide-react";
import { type KeyboardEvent as ReactKeyboardEvent, useEffect, useId, useRef, useState } from "react";
import { createPortal } from "react-dom";

import { cn } from "@/shared/lib/cn";
import { Avatar, Button, PrivacyNote } from "@/shared/ui";

import { useRate } from "../hooks/useRatings";
import { MAX_COMMENT_LENGTH, type PendingRating, rateErrorMessage, rateQuestion, starLabel, tripLine } from "../model/ratings";

type RateSheetProps = {
  pending: PendingRating | undefined;
  onClose: () => void;
  /** Called once the rating has been sent. */
  onRated: () => void;
};

const FOCUSABLE = 'button:not([disabled]), [href], input:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

/** Tab and Shift+Tab go round the dialog's controls rather than out to the page behind it. */
function keepFocusInside(event: ReactKeyboardEvent<HTMLDivElement>) {
  if (event.key !== "Tab") return;
  const controls = Array.from(event.currentTarget.querySelectorAll<HTMLElement>(FOCUSABLE));
  const first = controls[0];
  const last = controls[controls.length - 1];
  if (!first || !last) return;
  const active = document.activeElement;
  if (event.shiftKey && (active === first || active === event.currentTarget)) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && active === last) {
    event.preventDefault();
    first.focus();
  }
}

/**
 * Rate your trip (#169, mockup 09): stars and an optional comment for the driver or one of
 * the riders, then a thank-you. Ratings are double-blind, so the other person sees it once
 * they've rated too, or 3 days after the trip. A dialog over the page: centred on wide
 * screens, along the bottom on phones. Escape or the close button closes it.
 *
 * Keyboard: focus moves into the dialog when it opens and Tab stays inside it. Where focus
 * goes on close is up to the opener (RatePrompt puts it back on the Rate button).
 */
export function RateSheet({ pending, onClose, onRated }: RateSheetProps) {
  const titleId = useId();
  const dialog = useRef<HTMLDivElement>(null);

  // Into the dialog, so the title is read out and Tab starts at its first control.
  useEffect(() => {
    if (pending) dialog.current?.focus();
  }, [pending]);

  useEffect(() => {
    if (!pending) return;
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [pending, onClose]);

  if (!pending) return null;
  // At the end of <body>, over the whole page: the side panel it's opened from clips its
  // contents and sits under the map's layer.
  return createPortal(
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-ink/50 sm:items-center sm:p-6">
      <div
        ref={dialog}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        tabIndex={-1}
        onKeyDown={keepFocusInside}
        className="relative max-h-[92dvh] w-full max-w-lg overflow-y-auto rounded-t-xl bg-surface px-6 pt-8 pb-[max(env(safe-area-inset-bottom),2rem)] shadow-card sm:rounded-xl"
      >
        <button
          type="button"
          aria-label="Close"
          onClick={onClose}
          className="absolute top-5 right-5 flex size-11 items-center justify-center rounded-full bg-surface-muted"
        >
          <X aria-hidden="true" className="size-5" />
        </button>
        {/* Keyed so each person starts with no stars and an empty comment. */}
        <RateForm key={`${pending.tripId}:${pending.rateeId}`} pending={pending} titleId={titleId} onClose={onClose} onRated={onRated} />
      </div>
    </div>,
    document.body,
  );
}

function RateForm({
  pending,
  titleId,
  onClose,
  onRated,
}: {
  pending: PendingRating;
  titleId: string;
  onClose: () => void;
  onRated: () => void;
}) {
  const send = useRate();
  const done = useRef<HTMLButtonElement>(null);
  const [stars, setStars] = useState(0);
  const [hovered, setHovered] = useState(0);
  const [comment, setComment] = useState("");
  const name = pending.rateeFirstName;

  // Submit goes away with the thank-you, so focus moves to Done rather than being lost.
  useEffect(() => {
    if (send.isSuccess) done.current?.focus();
  }, [send.isSuccess]);

  if (send.isSuccess) {
    return (
      <div className="flex flex-col items-center pt-2 text-center">
        <span className="flex size-14 items-center justify-center rounded-full bg-brand-tint text-brand">
          <CircleCheck aria-hidden="true" className="size-7" />
        </span>
        <p id={titleId} role="status" className="mt-4 text-2xl font-extrabold">
          Thanks for rating {name}
        </p>
        <p className="mt-2 text-ink-soft">
          {name} will see it once they&apos;ve rated you too, or 3 days after the trip.
        </p>
        <Button ref={done} fullWidth className="mt-6" onClick={onClose}>
          Done
        </Button>
      </div>
    );
  }

  const shown = hovered || stars;
  const submit = () => {
    const text = comment.trim();
    send.mutate({ tripId: pending.tripId, rateeId: pending.rateeId, stars, comment: text ? text : null }, { onSuccess: onRated });
  };

  return (
    <div className="flex flex-col items-center text-center">
      <Avatar name={name} size="lg" tone="soft" />
      <h2 id={titleId} className="mt-4 text-2xl leading-tight font-extrabold">
        {rateQuestion(pending)}
      </h2>
      <p className="mt-1 font-semibold text-ink-soft">{tripLine(pending)}</p>

      <div
        role="radiogroup"
        aria-label="Stars"
        className="mt-6 flex gap-2"
        onMouseLeave={() => setHovered(0)}
      >
        {[1, 2, 3, 4, 5].map((n) => (
          <button
            key={n}
            type="button"
            role="radio"
            aria-checked={stars === n}
            aria-label={`${n} ${n === 1 ? "star" : "stars"}, ${starLabel(n)}`}
            onClick={() => setStars(n)}
            onMouseEnter={() => setHovered(n)}
            className="flex size-12 items-center justify-center rounded-full focus-visible:outline-2 focus-visible:outline-ink"
          >
            <Star
              aria-hidden="true"
              className={cn("size-10 transition-colors", n <= shown ? "fill-brand text-brand" : "text-line")}
            />
          </button>
        ))}
      </div>
      <p aria-hidden="true" className="mt-2 h-6 font-bold">
        {starLabel(shown)}
      </p>

      <label className="mt-4 block w-full text-left">
        <span className="font-bold">
          Add a comment <span className="font-normal text-ink-soft">(optional)</span>
        </span>
        <textarea
          value={comment}
          maxLength={MAX_COMMENT_LENGTH}
          rows={3}
          placeholder="Anything that would help next time?"
          onChange={(event) => setComment(event.target.value)}
          className="mt-2 w-full rounded-md border-2 border-line bg-surface-muted px-3 py-2 outline-none focus:border-ink"
        />
      </label>

      {send.isError && (
        <p role="alert" className="mt-2 w-full text-left text-sm font-semibold text-danger">
          {rateErrorMessage(send.error, pending)}
        </p>
      )}

      <Button fullWidth className="mt-4" disabled={stars === 0} loading={send.isPending} onClick={submit}>
        Submit rating
      </Button>
      <PrivacyNote className="mt-4 text-left">
        {name} sees your rating once they&apos;ve rated you too, or 3 days after the trip.
      </PrivacyNote>
    </div>
  );
}
