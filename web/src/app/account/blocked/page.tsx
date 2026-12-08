import type { Metadata } from "next";

import { RequireAuth } from "@/features/auth";
import { BlockedPeople } from "@/features/safety";

export const metadata: Metadata = { title: "Blocked people · GetDrove" };

/** /account/blocked: the people the student has blocked, to unblock them (#175). */
export default function BlockedPage() {
  return (
    <RequireAuth>
      <BlockedPeople />
    </RequireAuth>
  );
}
