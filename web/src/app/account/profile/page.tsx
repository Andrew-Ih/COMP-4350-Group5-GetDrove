import type { Metadata } from "next";

import { RequireAuth } from "@/features/auth";
import { YourProfile } from "@/features/profile";

export const metadata: Metadata = { title: "Your profile · GetDrove" };

/** /account/profile: the student's own profile, as others see it (#172). */
export default function ProfilePage() {
  return (
    <RequireAuth>
      <YourProfile />
    </RequireAuth>
  );
}
