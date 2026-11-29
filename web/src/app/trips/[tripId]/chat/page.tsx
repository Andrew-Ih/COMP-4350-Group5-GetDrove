import type { Metadata } from "next";

import { RequireAuth } from "@/features/auth";
import { TripChat } from "@/features/chat";

export const metadata: Metadata = { title: "Trip chat · GetDrove" };

/** /trips/{tripId}/chat: the trip's group chat (#64), for its driver and riders. */
export default async function TripChatPage({ params }: { params: Promise<{ tripId: string }> }) {
  const { tripId } = await params;
  return (
    <RequireAuth>
      <TripChat tripId={tripId} />
    </RequireAuth>
  );
}
