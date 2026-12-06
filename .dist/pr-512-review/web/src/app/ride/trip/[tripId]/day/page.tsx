import type { Metadata } from "next";

import { RequireAuth } from "@/features/auth";
import { RiderTripDay } from "@/features/ride";

export const metadata: Metadata = { title: "Your trip today · GetDrove" };

/** /ride/trip/{tripId}/day: the rider's trip-day screen (#162). */
export default async function RiderTripDayPage({ params }: { params: Promise<{ tripId: string }> }) {
  const { tripId } = await params;
  return (
    <RequireAuth>
      <RiderTripDay tripId={tripId} />
    </RequireAuth>
  );
}
