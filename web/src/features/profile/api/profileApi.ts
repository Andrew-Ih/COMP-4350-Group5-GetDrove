import { accountsApi, unwrap } from "@/shared/api";

/** GET /api/accounts/users/{userId}/profile: what other students see about someone. */
export function getPublicProfile(userId: string) {
  return unwrap(accountsApi.GET("/users/{user_id}/profile", { params: { path: { user_id: userId } } }));
}
