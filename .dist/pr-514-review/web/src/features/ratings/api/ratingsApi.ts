import { accountsApi, unwrap } from "@/shared/api";

import type { RateRequest } from "../model/ratings";

/** GET /api/accounts/ratings/pending: the people the student can still rate, most recent trip first. */
export function getPendingRatings() {
  return unwrap(accountsApi.GET("/ratings/pending"));
}

/** POST /api/accounts/ratings: 1-5 stars and an optional comment, once per person per trip. */
export function rate(body: RateRequest) {
  return unwrap(accountsApi.POST("/ratings", { body }));
}
