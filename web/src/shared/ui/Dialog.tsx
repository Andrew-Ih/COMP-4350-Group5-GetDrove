"use client";

import { X } from "lucide-react";
import { type KeyboardEvent as ReactKeyboardEvent, type ReactNode, useEffect, useRef } from "react";
import { createPortal } from "react-dom";

const FOCUSABLE = 'button:not([disabled]), [href], input:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

/** Tab and Shift+Tab go round the dialog's controls rather than out to the page behind it. */
function keepFocusInside(event: ReactKeyboardEvent<HTMLDivElement>) {
  if (event.key !== "Tab") return;
  const controls = Array.from(event.currentTarget.querySelectorAll<HTMLElement>(FOCUSABLE));
  const first = controls[0];
  const last = controls[controls.length - 1];
  if (!first || !last) return;
  const active = document.activeElement;
  if (event.shiftKey && (active === first || active === event.currentTarget)) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && active === last) {
    event.preventDefault();
    first.focus();
  }
}

export type DialogProps = {
  open: boolean;
  onClose: () => void;
  /** The id of the element that names the dialog (its heading). */
  labelledBy: string;
  children: ReactNode;
};

/**
 * A dialog over the page: centred on wide screens, along the bottom on phones, e.g. rating
 * a trip or reporting someone. Escape or the close button closes it.
 *
 * Keyboard: focus moves into the dialog when it opens and Tab stays inside it. Where focus
 * goes on close is up to the opener (usually back to the button that opened it).
 */
export function Dialog({ open, onClose, labelledBy, children }: DialogProps) {
  const dialog = useRef<HTMLDivElement>(null);

  // Into the dialog, so the title is read out and Tab starts at its first control.
  useEffect(() => {
    if (open) dialog.current?.focus();
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;
  // At the end of <body>, over the whole page: a side panel it's opened from clips its
  // contents and sits under the map's layer.
  return createPortal(
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-ink/50 sm:items-center sm:p-6">
      <div
        ref={dialog}
        role="dialog"
        aria-modal="true"
        aria-labelledby={labelledBy}
        tabIndex={-1}
        onKeyDown={keepFocusInside}
        className="relative max-h-[92dvh] w-full max-w-lg overflow-y-auto rounded-t-xl bg-surface px-6 pt-8 pb-[max(env(safe-area-inset-bottom),2rem)] shadow-card sm:rounded-xl"
      >
        <button
          type="button"
          aria-label="Close"
          onClick={onClose}
          className="absolute top-5 right-5 flex size-11 items-center justify-center rounded-full bg-surface-muted"
        >
          <X aria-hidden="true" className="size-5" />
        </button>
        {children}
      </div>
    </div>,
    document.body,
  );
}
