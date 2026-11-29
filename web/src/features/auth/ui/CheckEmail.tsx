"use client";

import { MailCheck } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { getAccessToken, refreshSession, subscribeToSession } from "@/shared/api";

import { AFTER_LOGIN } from "../model/login";
import { ResendButton } from "./ResendButton";

/**
 * Shown after signing up: the verification email is on its way. Opening the link logs the
 * student in (ADR 0028), and this tab follows by itself: the verify page tells the other
 * tabs (session.ts), and in case the browser can't, this tab also looks for the session
 * whenever the student comes back to it.
 */
export function CheckEmail({ email, onStartOver }: { email: string; onStartOver: () => void }) {
  const router = useRouter();

  useEffect(() => {
    const goIfLoggedIn = () => {
      if (getAccessToken()) router.replace(AFTER_LOGIN);
    };
    const lookWhenBack = () => {
      if (document.visibilityState === "visible" && !getAccessToken()) void refreshSession();
    };
    const unsubscribe = subscribeToSession(goIfLoggedIn);
    document.addEventListener("visibilitychange", lookWhenBack);
    goIfLoggedIn();
    return () => {
      unsubscribe();
      document.removeEventListener("visibilitychange", lookWhenBack);
    };
  }, [router]);

  return (
    <div>
      <span className="flex size-12 items-center justify-center rounded-full bg-brand-tint text-brand">
        <MailCheck aria-hidden="true" className="size-6" />
      </span>
      <h1 className="mt-5 text-3xl leading-tight">Check your email</h1>
      <p className="mt-2 text-ink-soft">
        We sent a link to <strong className="text-ink">{email}</strong>. Open it within 24 hours to
        verify your account. You&apos;ll be logged in, and this page moves on by itself.
      </p>
      <p className="mt-3 text-ink-soft">Can&apos;t find it? Check your junk folder.</p>

      <div className="mt-6 flex flex-col gap-3">
        <ResendButton email={email} label="Send it again" variant="secondary" size="md" fullWidth />
        <button type="button" onClick={onStartOver} className="text-sm font-bold underline underline-offset-4">
          Wrong email? Start again
        </button>
        <p className="text-center text-sm text-ink-soft">
          Verified on another device?{" "}
          <Link href="/login" className="font-bold text-ink underline underline-offset-4">
            Log in
          </Link>
        </p>
      </div>
    </div>
  );
}
