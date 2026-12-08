import type { ApiError } from "@/shared/api";
import type { components } from "@/shared/api/generated/accounts";

export type BlockedUser = components["schemas"]["BlockedUser"];
export type ReportRequest = components["schemas"]["ReportRequest"];
export type ReportReason = ReportRequest["reason"];
export type ReportReceipt = components["schemas"]["ReportReceipt"];

export const MAX_REPORT_DETAILS = 1000;

const REASONS: Array<{ value: ReportReason; label: string }> = [
  { value: "unsafe_driving", label: "Unsafe driving" },
  { value: "no_show", label: "Didn't show up" },
  { value: "harassment", label: "Harassment" },
  { value: "inappropriate", label: "Inappropriate behaviour" },
  { value: "other", label: "Something else" },
];

/** The reasons to offer. Unsafe driving only makes sense about a driver. */
export function reportReasons(role: "driver" | "rider" | undefined): Array<{ value: ReportReason; label: string }> {
  return role === "rider" ? REASONS.filter((r) => r.value !== "unsafe_driving") : REASONS;
}

/** What to say when reporting or blocking fails. */
export function safetyErrorMessage(error: ApiError, name: string, action: "report" | "block"): string {
  if (error.code === "user_not_found") return `We couldn't find ${name}'s account.`;
  if (error.code === "cannot_report_self" || error.code === "cannot_block_self") return `You can't ${action} yourself.`;
  return action === "report" ? "We couldn't send your report. Try again." : `We couldn't block ${name}. Try again.`;
}

/** "Blocked Dec 4". */
export function blockedOn(iso: string): string {
  return `Blocked ${new Date(iso).toLocaleDateString("en-US", { month: "short", day: "numeric" })}`;
}
