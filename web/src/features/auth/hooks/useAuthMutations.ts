"use client";

import { useMutation } from "@tanstack/react-query";

import { announceLogin, type ApiError, startSession } from "@/shared/api";

import { login, resendVerification, signup, verifyEmail } from "../api/authApi";
import type { LoginValues } from "../model/login";
import type { SignupValues } from "../model/signup";

export function useSignup() {
  return useMutation<Awaited<ReturnType<typeof signup>>, ApiError, SignupValues>({ mutationFn: signup });
}

/**
 * Verifies the email and logs the student in (ADR 0028), here and in their other tabs, such
 * as the "Check your email" tab they signed up in.
 */
export function useVerifyEmail() {
  return useMutation<Awaited<ReturnType<typeof verifyEmail>>, ApiError, string>({
    mutationFn: verifyEmail,
    onSuccess: (token) => {
      startSession(token);
      announceLogin();
    },
  });
}

export function useResendVerification() {
  return useMutation<unknown, ApiError, string>({ mutationFn: resendVerification });
}

/** Logs in and keeps the access token in memory for every later API call. */
export function useLogin() {
  return useMutation<Awaited<ReturnType<typeof login>>, ApiError, LoginValues>({
    mutationFn: login,
    // Keeps the token in memory and refreshes it before it expires.
    onSuccess: (token) => startSession(token),
  });
}
