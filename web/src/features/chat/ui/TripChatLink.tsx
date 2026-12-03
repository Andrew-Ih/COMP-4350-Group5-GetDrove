import { MessageCircle } from "lucide-react";
import Link from "next/link";

import { cn } from "@/shared/lib/cn";
import { buttonStyles } from "@/shared/ui";

import { chatHref } from "../model/chat";

/** "Trip chat", for the trip's driver and its accepted riders: the only people who can open it. */
export function TripChatLink({ tripId, className }: { tripId: string; className?: string }) {
  return (
    <Link href={chatHref(tripId)} className={cn(buttonStyles({ variant: "secondary", size: "md", fullWidth: true }), className)}>
      <MessageCircle aria-hidden="true" className="size-5" /> Trip chat
    </Link>
  );
}
