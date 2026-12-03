"use client";

import { CircleCheck, Clock, Link2Off, MailCheck } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { type ReactNode, useEffect } from "react";

import { NETWORK_ERROR } from "@/shared/api";
import { Button, buttonStyles } from "@/shared/ui";

import { useVerifyEmail } from "../hooks/useAuthMutations";
import { AFTER_LOGIN } from "../model/login";
import { FormAlert } from "./FormAlert";
import { ResendForm } from "./ResendForm";

function Heading({ icon, title, children }: { icon: ReactNode; title: string; children: ReactNode }) {
  return (
    <div>
      {icon}
      <h1 className="mt-5 text-3xl leading-tight">{title}</h1>
      <div className="mt-2 text-ink-soft">{children}</div>
    </div>
  );
}

const iconClass = "flex size-12 items-center justify-center rounded-full";

/**
 * The page the verification email links to (/verify?token=…). The student presses "Verify my
 * email" to send the token; the page doesn't send it on its own. Email security scanners
 * (Microsoft 365 for UofM addresses) open every link before the student does, and a page
 * that verified on load let them use up the link (and get the session). Then it shows the
 * result: verified, expired (with a form for a new link), or not valid.
 * Verifying logs the student in (ADR 0028), so it goes straight on to the rider home.
 */
export function VerifyEmail({ token }: { token: string | undefined }) {
  const router = useRouter();
  const verify = useVerifyEmail();

  useEffect(() => {
    if (verify.isSuccess) router.replace(AFTER_LOGIN);
  }, [verify.isSuccess, router]);

  if (!token) {
    return (
      <>
        <Heading
          icon={<span className={`${iconClass} bg-surface-muted`}><Link2Off aria-hidden="true" className="size-6" /></span>}
          title="This link is incomplete"
        >
          Open the link from your verification email again, or ask for a new one.
        </Heading>
        <div className="mt-6"><ResendForm /></div>
      </>
    );
  }

  if (verify.isSuccess) {
    return (
      <>
        <Heading
          icon={<span className={`${iconClass} bg-brand-tint text-brand`}><CircleCheck aria-hidden="true" className="size-6" /></span>}
          title="You're verified"
        >
          Your UofM email is confirmed, and you&apos;re logged in. Taking you to GetDrove…
        </Heading>
        <Link href={AFTER_LOGIN} className={`${buttonStyles({ size: "md", fullWidth: true })} mt-6`}>
          Continue
        </Link>
      </>
    );
  }

  if (verify.isError) {
    if (verify.error.code === "token_expired") {
      return (
        <>
          <Heading
            icon={<span className={`${iconClass} bg-surface-muted`}><Clock aria-hidden="true" className="size-6" /></span>}
            title="This link has expired"
          >
            Verification links last 24 hours. Enter your UofM email and we&apos;ll send a new one.
          </Heading>
          <div className="mt-6"><ResendForm /></div>
        </>
      );
    }
    if (verify.error.code === "invalid_token") {
      return (
        <>
          <Heading
            icon={<span className={`${iconClass} bg-surface-muted`}><Link2Off aria-hidden="true" className="size-6" /></span>}
            title="This link doesn't work"
          >
            It may have been used already, or replaced by a newer link. If you&apos;ve already verified,
            just log in.
          </Heading>
          <Link href="/login" className={`${buttonStyles({ size: "md", fullWidth: true })} mt-6`}>
            Log in
          </Link>
          <p className="mt-6 mb-4 font-bold">Still need to verify?</p>
          <ResendForm />
        </>
      );
    }
    return (
      <>
        <Heading
          icon={<span className={`${iconClass} bg-surface-muted`}><Link2Off aria-hidden="true" className="size-6" /></span>}
          title="We couldn't verify your email"
        >
          {verify.error.code === NETWORK_ERROR ? "We couldn't reach GetDrove." : "Something went wrong on our side."}
        </Heading>
        <div className="mt-6"><FormAlert>{verify.error.problem.detail}</FormAlert></div>
        <button
          type="button"
          onClick={() => verify.mutate(token)}
          className={`${buttonStyles({ variant: "secondary", size: "md", fullWidth: true })} mt-6`}
        >
          Try again
        </button>
      </>
    );
  }

  return (
    <>
      <Heading
        icon={<span className={`${iconClass} bg-brand-tint text-brand`}><MailCheck aria-hidden="true" className="size-6" /></span>}
        title="Verify your UofM email"
      >
        One step left: confirm this is your email to finish signing up.
      </Heading>
      {/* Only on a press, never on load: a token works once (see above). */}
      <Button fullWidth className="mt-6" loading={verify.isPending} onClick={() => verify.mutate(token)}>
        Verify my email
      </Button>
    </>
  );
}
