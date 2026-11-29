import type { Metadata } from "next";

import { RequireAuth } from "@/features/auth";
import { EarningsPage } from "@/features/payments";

export const metadata: Metadata = { title: "Earnings · GetDrove" };

/** /drive/earnings: the driver's earnings (#166). */
export default function DriverEarningsPage() {
  return (
    <RequireAuth>
      <EarningsPage />
    </RequireAuth>
  );
}
