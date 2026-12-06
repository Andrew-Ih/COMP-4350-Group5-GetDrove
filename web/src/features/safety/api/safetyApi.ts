import { accountsApi, unwrap } from "@/shared/api";

import type { ReportRequest } from "../model/safety";

/** GET /api/accounts/blocks: the people the student has blocked, most recent first. */
export function getBlocks() {
  return unwrap(accountsApi.GET("/blocks"));
}

/** PUT /api/accounts/blocks/{userId}: block someone. They aren't told. */
export function block(userId: string) {
  return unwrap(accountsApi.PUT("/blocks/{user_id}", { params: { path: { user_id: userId } } }));
}

/** DELETE /api/accounts/blocks/{userId}: unblock someone. */
export function unblock(userId: string) {
  return unwrap(accountsApi.DELETE("/blocks/{user_id}", { params: { path: { user_id: userId } } }));
}

/** POST /api/accounts/reports: report someone to the team. They never see it. */
export function report(body: ReportRequest) {
  return unwrap(accountsApi.POST("/reports", { body }));
}
