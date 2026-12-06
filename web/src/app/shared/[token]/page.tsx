import type { Metadata } from "next";

import { SharedTripPage } from "@/features/share";

export const metadata: Metadata = { title: "A shared trip · GetDrove", robots: { index: false, follow: false } };

/** /shared/{token}: the page a rider's share link opens (#80). Public: no login. */
export default async function SharedPage({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  return <SharedTripPage token={token} />;
}
