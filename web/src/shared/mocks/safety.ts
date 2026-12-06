import { delay, http, HttpResponse } from "msw";

import type { components as Accounts } from "@/shared/api/generated/accounts";

import { driverProfile, maya } from "./data";

/**
 * Mock API for reporting and blocking (#77): GET/PUT/DELETE /api/accounts/blocks and
 * POST /api/accounts/reports, matching the Accounts contract. Sam is blocked from the
 * start so /account/blocked has someone on it. Blocking yourself is a 422. Anyone else
 * can be blocked or reported; their name comes from the other mocks.
 *   /account/blocked, and Report or block on any trip screen
 */

type BlockedUser = Accounts["schemas"]["BlockedUser"];
type ReportRequest = Accounts["schemas"]["ReportRequest"];

const KNOWN: Record<string, string> = {
  "d0d0d0d0-0000-4000-8000-000000000001": "Andrew",
  "c2c2c2c2-0000-4000-8000-000000000002": "Priya",
  "b1b1b1b1-0000-4000-8000-000000000004": "Liam",
  "b1b1b1b1-0000-4000-8000-000000000005": "Noor",
};

/** "r-liam" (the riders in the request and trip-day mocks) is Liam. */
function nameOf(userId: string): string {
  if (KNOWN[userId]) return KNOWN[userId];
  if (userId.startsWith("r-")) return userId.charAt(2).toUpperCase() + userId.slice(3);
  return driverProfile(userId)?.firstName ?? "A student";
}

function initialBlocks(): BlockedUser[] {
  return [{ userId: "e5e5e5e5-0000-4000-8000-000000000009", firstName: "Sam", blockedAt: new Date(Date.now() - 9 * 86_400_000).toISOString() }];
}

let blocks = initialBlocks();

/** For tests: back to just Sam. */
export function resetMockBlocks() {
  blocks = initialBlocks();
}

function problem(status: number, code: string, detail: string, instance: string) {
  return HttpResponse.json(
    { type: "about:blank", title: detail, status, detail, instance, code, requestId: "mock" },
    { status, headers: { "Content-Type": "application/problem+json" } },
  );
}

export const safetyHandlers = [
  http.get("*/api/accounts/blocks", async () => {
    await delay(150);
    return HttpResponse.json({ items: blocks });
  }),

  http.put("*/api/accounts/blocks/:userId", async ({ params }) => {
    await delay(300);
    const userId = String(params.userId);
    if (userId === maya.id) return problem(422, "cannot_block_self", "You can't block yourself", `/blocks/${userId}`);
    if (!blocks.some((b) => b.userId === userId)) {
      blocks = [{ userId, firstName: nameOf(userId), blockedAt: new Date().toISOString() }, ...blocks];
    }
    return new HttpResponse(null, { status: 204 });
  }),

  http.delete("*/api/accounts/blocks/:userId", async ({ params }) => {
    await delay(300);
    blocks = blocks.filter((b) => b.userId !== params.userId);
    return new HttpResponse(null, { status: 204 });
  }),

  http.post("*/api/accounts/reports", async ({ request }) => {
    await delay(300);
    const body = (await request.json()) as ReportRequest;
    if (body.userId === maya.id) return problem(422, "cannot_report_self", "You can't report yourself", "/reports");
    return HttpResponse.json({ id: crypto.randomUUID(), createdAt: new Date().toISOString() }, { status: 201 });
  }),
];
