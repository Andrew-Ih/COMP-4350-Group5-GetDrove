import type { Metadata } from "next";

import { RequireAuth } from "@/features/auth";
import { DriverTripDay } from "@/features/drive";

export const metadata: Metadata = { title: "Your trip today · GetDrove" };

/** /drive/trips/{tripId}/day: the driver's in-trip screen (#157). */
export default async function DriverTripDayPage({ params }: { params: Promise<{ tripId: string }> }) {
  const { tripId } = await params;
  return (
    <RequireAuth>
      <DriverTripDay tripId={tripId} />
    </RequireAuth>
  );
}
