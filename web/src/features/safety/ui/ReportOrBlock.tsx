"use client";

import { Ban, CircleCheck, Flag } from "lucide-react";
import Link from "next/link";
import { type ReactNode, useCallback, useId, useRef, useState } from "react";

import { cn } from "@/shared/lib/cn";
import { Button, Dialog, PrivacyNote } from "@/shared/ui";

import { useBlock, useReport } from "../hooks/useSafety";
import { MAX_REPORT_DETAILS, type ReportReason, reportReasons, safetyErrorMessage } from "../model/safety";

type Step = "choose" | "report" | "reported" | "block" | "blocked";

type ReportOrBlockProps = {
  userId: string;
  firstName: string;
  /** Their role on the trip: a rider can't be reported for unsafe driving. */
  role?: "driver" | "rider";
  /** The trip it happened on, sent with a report. */
  tripId?: string;
  /**
   * "button": a full-width button, "Report or block Andrew", where there's room (the rider's
   * trip day). "text": a bold link-style line under a name. "compact": the flag and "Report",
   * for the rows in a list of riders.
   */
  look?: "button" | "text" | "compact";
  className?: string;
};

/**
 * Report or block someone (#77, #175), from the screens that show another student: the
 * driver on a trip, the riders on the driver's screens. A report goes to the GetDrove team
 * with a reason; blocking hides each other's trips and requests (#174). Neither is told.
 * Blocked people are listed, and can be unblocked, at /account/blocked.
 */
export function ReportOrBlock({ userId, firstName, role, tripId, look = "text", className }: ReportOrBlockProps) {
  const [step, setStep] = useState<Step | undefined>();
  const opener = useRef<HTMLButtonElement>(null);
  const close = useCallback(() => {
    setStep(undefined);
    opener.current?.focus();
  }, []);

  return (
    <>
      {look === "button" ? (
        <Button ref={opener} variant="secondary" size="md" fullWidth className={className} onClick={() => setStep("choose")}>
          <Flag aria-hidden="true" className="size-5" /> Report or block {firstName}
        </Button>
      ) : (
        <button
          ref={opener}
          type="button"
          aria-label={`Report or block ${firstName}`}
          title={`Report or block ${firstName}`}
          onClick={() => setStep("choose")}
          className={cn(
            "inline-flex items-center gap-1.5 rounded-md font-semibold focus-visible:outline-2 focus-visible:outline-ink",
            look === "compact"
              ? "-mx-1 px-1 py-0.5 text-xs text-ink-soft hover:bg-surface-muted hover:text-ink"
              : "py-2 text-sm text-ink underline underline-offset-2 hover:text-ink-soft",
            className,
          )}
        >
          <Flag aria-hidden="true" className={look === "compact" ? "size-3.5" : "size-4"} />
          {look === "text" ? "Report or block" : "Report"}
        </button>
      )}
      <SafetyDialog step={step} setStep={setStep} onClose={close} userId={userId} firstName={firstName} role={role} tripId={tripId} />
    </>
  );
}

function SafetyDialog({
  step,
  setStep,
  onClose,
  userId,
  firstName,
  role,
  tripId,
}: {
  step: Step | undefined;
  setStep: (step: Step) => void;
  onClose: () => void;
  userId: string;
  firstName: string;
  role?: "driver" | "rider";
  tripId?: string;
}) {
  const titleId = useId();
  return (
    <Dialog open={step !== undefined} onClose={onClose} labelledBy={titleId}>
      {step === "choose" && (
        <>
          <h2 id={titleId} className="pr-12 text-2xl font-extrabold">
            Report or block {firstName}
          </h2>
          <div className="mt-6 space-y-3">
            <Choice
              icon={<Flag aria-hidden="true" className="size-5" />}
              title={`Report ${firstName}`}
              text="Tell the GetDrove team about a problem. We review every report."
              onClick={() => setStep("report")}
            />
            <Choice
              icon={<Ban aria-hidden="true" className="size-5" />}
              title={`Block ${firstName}`}
              text="You won't see each other's trips, and neither of you can request a seat on the other's."
              onClick={() => setStep("block")}
            />
          </div>
          <PrivacyNote className="mt-6">{firstName} isn&apos;t told either way.</PrivacyNote>
        </>
      )}
      {step === "report" && (
        <ReportForm
          titleId={titleId}
          userId={userId}
          firstName={firstName}
          role={role}
          tripId={tripId}
          onBack={() => setStep("choose")}
          onSent={() => setStep("reported")}
        />
      )}
      {step === "reported" && (
        <Done titleId={titleId} title="Thanks for telling us" onClose={onClose}>
          <p>The GetDrove team will look into it. {firstName} won&apos;t see your report.</p>
          <Button variant="secondary" size="md" fullWidth className="mt-6" onClick={() => setStep("block")}>
            <Ban aria-hidden="true" className="size-4" /> Block {firstName} too
          </Button>
        </Done>
      )}
      {step === "block" && <BlockConfirm titleId={titleId} userId={userId} firstName={firstName} onBack={() => setStep("choose")} onBlocked={() => setStep("blocked")} />}
      {step === "blocked" && (
        <Done titleId={titleId} title={`${firstName} is blocked`} onClose={onClose}>
          <p>
            You won&apos;t see each other&apos;s trips from now on. To undo it, go to{" "}
            <Link href="/account/blocked" className="font-bold underline underline-offset-2">
              Blocked people
            </Link>
            .
          </p>
        </Done>
      )}
    </Dialog>
  );
}

function Choice({ icon, title, text, onClick }: { icon: ReactNode; title: string; text: string; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="flex w-full items-start gap-3 rounded-lg border-2 border-line px-4 py-3 text-left hover:border-ink focus-visible:outline-2 focus-visible:outline-ink"
    >
      <span className="mt-0.5 shrink-0">{icon}</span>
      <span>
        <span className="block font-bold">{title}</span>
        <span className="block text-sm text-ink-soft">{text}</span>
      </span>
    </button>
  );
}

function ReportForm({
  titleId,
  userId,
  firstName,
  role,
  tripId,
  onBack,
  onSent,
}: {
  titleId: string;
  userId: string;
  firstName: string;
  role?: "driver" | "rider";
  tripId?: string;
  onBack: () => void;
  onSent: () => void;
}) {
  const send = useReport();
  const [reason, setReason] = useState<ReportReason>();
  const [details, setDetails] = useState("");
  const reasonsId = useId();

  const submit = () => {
    if (!reason) return;
    const text = details.trim();
    send.mutate({ userId, tripId: tripId ?? null, reason, details: text ? text : null }, { onSuccess: onSent });
  };

  return (
    <>
      <h2 id={titleId} className="pr-12 text-2xl font-extrabold">
        Report {firstName}
      </h2>
      <p id={reasonsId} className="mt-4 font-bold">
        What happened?
      </p>
      <div role="radiogroup" aria-labelledby={reasonsId} className="mt-2 space-y-2">
        {reportReasons(role).map((option) => (
          <label
            key={option.value}
            className={cn(
              "flex cursor-pointer items-center gap-3 rounded-lg border-2 px-4 py-3 font-semibold",
              reason === option.value ? "border-ink" : "border-line",
            )}
          >
            <input
              type="radio"
              name={`${reasonsId}-reason`}
              value={option.value}
              checked={reason === option.value}
              onChange={() => setReason(option.value)}
              className="size-4 accent-ink"
            />
            {option.label}
          </label>
        ))}
      </div>

      <label className="mt-4 block">
        <span className="font-bold">
          Tell us more <span className="font-normal text-ink-soft">(optional)</span>
        </span>
        <textarea
          value={details}
          maxLength={MAX_REPORT_DETAILS}
          rows={3}
          onChange={(event) => setDetails(event.target.value)}
          className="mt-2 w-full rounded-md border-2 border-line bg-surface-muted px-3 py-2 outline-none focus:border-ink"
        />
      </label>

      {send.isError && (
        <p role="alert" className="mt-2 text-sm font-semibold text-danger">
          {safetyErrorMessage(send.error, firstName, "report")}
        </p>
      )}

      <div className="mt-4 grid grid-cols-2 gap-3">
        <Button variant="secondary" size="md" onClick={onBack} disabled={send.isPending}>
          Back
        </Button>
        <Button size="md" disabled={!reason} loading={send.isPending} onClick={submit}>
          Send report
        </Button>
      </div>
      <PrivacyNote className="mt-4">Only the GetDrove team sees reports. If you&apos;re in danger, call 911.</PrivacyNote>
    </>
  );
}

function BlockConfirm({
  titleId,
  userId,
  firstName,
  onBack,
  onBlocked,
}: {
  titleId: string;
  userId: string;
  firstName: string;
  onBack: () => void;
  onBlocked: () => void;
}) {
  const send = useBlock();
  return (
    <>
      <h2 id={titleId} className="pr-12 text-2xl font-extrabold">
        Block {firstName}?
      </h2>
      <ul className="mt-4 list-disc space-y-1 pl-5 text-ink-soft">
        <li>You won&apos;t see {firstName}&apos;s trips, and they won&apos;t see yours.</li>
        <li>Neither of you can request a seat on the other&apos;s trips.</li>
        <li>{firstName} isn&apos;t told. You can unblock them any time.</li>
      </ul>
      {send.isError && (
        <p role="alert" className="mt-3 text-sm font-semibold text-danger">
          {safetyErrorMessage(send.error, firstName, "block")}
        </p>
      )}
      <div className="mt-6 grid grid-cols-2 gap-3">
        <Button variant="secondary" size="md" onClick={onBack} disabled={send.isPending}>
          Back
        </Button>
        <Button variant="dark" size="md" loading={send.isPending} onClick={() => send.mutate(userId, { onSuccess: onBlocked })}>
          Block {firstName}
        </Button>
      </div>
    </>
  );
}

function Done({ titleId, title, onClose, children }: { titleId: string; title: string; onClose: () => void; children: ReactNode }) {
  // The button that brought the user here has gone, so focus goes to Done rather than being lost.
  const focusDone = useCallback((node: HTMLButtonElement | null) => node?.focus(), []);
  return (
    <div className="flex flex-col items-center pt-2 text-center">
      <span className="flex size-14 items-center justify-center rounded-full bg-brand-tint text-brand">
        <CircleCheck aria-hidden="true" className="size-7" />
      </span>
      <h2 id={titleId} role="status" className="mt-4 text-2xl font-extrabold">
        {title}
      </h2>
      <div className="mt-2 w-full text-ink-soft">{children}</div>
      <Button ref={focusDone} fullWidth className="mt-6" onClick={onClose}>
        Done
      </Button>
    </div>
  );
}
