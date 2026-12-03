"use client";

import { LocateFixed, MapPin } from "lucide-react";
import { type FormEvent, type ReactNode, useId, useState } from "react";

import { cn } from "@/shared/lib/cn";
import type { LngLat } from "@/shared/map";
import { Button, Spinner } from "@/shared/ui";

import { useFindPlaces } from "../hooks/useFindPlaces";
import { MIN_QUERY_LENGTH, NOT_FOUND_MESSAGE, placeErrorMessage, placePoint, TOO_SHORT_MESSAGE } from "../model/places";

type AddressSearchProps = {
  /** The row's name, e.g. "Pickup area". */
  label: ReactNode;
  /** The area chosen so far, by its neighbourhood: shown in the field until the student types. */
  chosen?: string;
  /**
   * The chosen point. Every new one, however it was chosen and even at the same coordinates,
   * drops any half-typed address: parents set a new array for each selection.
   */
  point?: LngLat;
  locating: boolean;
  onLocate: () => void;
  onPick: (point: LngLat) => void;
};

/**
 * The "your area" row of the ride and post-trip forms: where the student chooses their
 * area by typing an address or a place (#257), by sharing their location (the button on the
 * right), or by tapping the map. It's one field: it shows the chosen area, and tapping it
 * clears it for typing (the chosen area stays as the placeholder). The student types, presses
 * Search (or Enter) and picks one of the matches; picking one calls `onPick` with its point,
 * exactly like tapping the map there. Leaving the field without picking, or Escape, shows the
 * chosen area again.
 *
 * What was typed is sent once per search, never in the URL or browser storage. It's held in
 * memory only while the matches are on screen: picking one, or typing again, drops it.
 *
 * Each new selection (a map tap, the location button, or a match) starts the field afresh:
 * anything typed but not picked, and its matches, are dropped, even in the same place, so
 * the field always shows where the point is.
 */
export function AddressSearch(props: AddressSearchProps) {
  // Counts selections by the point's identity, not its value: using your location twice can
  // give the same coordinates, and that's still a new selection.
  const [seen, setSeen] = useState(props.point);
  const [selection, setSelection] = useState(0);
  if (props.point !== seen) {
    setSeen(props.point);
    setSelection(selection + 1);
  }
  return <AreaField key={selection} {...props} />;
}

function AreaField({ label, chosen, locating, onLocate, onPick }: AddressSearchProps) {
  const id = useId();
  const [query, setQuery] = useState("");
  const [message, setMessage] = useState<string>();
  const [showMatches, setShowMatches] = useState(false);
  const [editing, setEditing] = useState(false);
  const search = useFindPlaces();

  function stopEditing() {
    setEditing(false);
    setQuery("");
    setMessage(undefined);
    setShowMatches(false);
    search.reset(); // drops what was typed and the matches
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    const typed = query.trim();
    if (typed.length < MIN_QUERY_LENGTH) {
      setMessage(TOO_SHORT_MESSAGE);
      return;
    }
    setMessage(undefined);
    search.mutate(typed, {
      onSuccess: ({ places }) => {
        setShowMatches(places.length > 0);
        if (places.length === 0) setMessage(NOT_FOUND_MESSAGE);
      },
      onError: (error) => {
        setShowMatches(false);
        setMessage(placeErrorMessage(error));
      },
    });
  }

  const places = showMatches ? (search.data?.places ?? []) : [];

  return (
    <div className="py-3">
      <div className="flex items-start gap-4">
        <span aria-hidden="true" className="mt-1.5 size-3 shrink-0 rounded-full bg-ink" />
        <div className="min-w-0 flex-1">
          <div className="text-sm font-semibold text-ink-soft">{label}</div>
          <form role="search" aria-label="Find an address" onSubmit={submit} className="flex items-center gap-2">
            <label htmlFor={`${id}-address`} className="sr-only">
              Address or place
            </label>
            <input
              id={`${id}-address`}
              type="search"
              enterKeyHint="search"
              autoComplete="off"
              maxLength={200}
              placeholder={editing && chosen ? chosen : "Type an address, or tap the map"}
              value={editing ? query : (chosen ?? "")}
              onFocus={() => setEditing(true)}
              // Keep typing mode while there's text: tapping a match blurs the field first.
              onBlur={() => query.trim() === "" && stopEditing()}
              onKeyDown={(event) => {
                if (event.key === "Escape") {
                  stopEditing();
                  event.currentTarget.blur();
                }
              }}
              onChange={(event) => {
                setEditing(true);
                setQuery(event.target.value);
                setMessage(undefined);
                // Old matches, or a search still running, are for what was typed before: drop
                // them, so a late answer never shows matches for text that has since changed.
                setShowMatches(false);
                search.reset();
              }}
              className="h-9 min-w-0 flex-1 truncate bg-transparent text-lg font-bold outline-none placeholder:text-subtle"
            />
            {editing && query.trim() !== "" && (
              <Button type="submit" size="sm" variant="dark" loading={search.isPending}>
                Search
              </Button>
            )}
          </form>
        </div>
        <button
          type="button"
          onClick={onLocate}
          aria-label="Use my location"
          className="flex size-10 shrink-0 items-center justify-center rounded-full hover:bg-line"
        >
          {locating ? <Spinner className="size-5" /> : <LocateFixed className="size-5" />}
        </button>
      </div>

      {places.length > 0 && (
        <ul aria-label="Matching places" className="mt-2 ml-7 divide-y divide-line rounded-md border border-line bg-surface">
          {places.map((place) => (
            <li key={`${place.label}-${place.lat}-${place.lng}`}>
              <button
                type="button"
                onClick={() => {
                  onPick(placePoint(place));
                  stopEditing();
                }}
                className="flex w-full items-center gap-3 px-3 py-2.5 text-left font-semibold hover:bg-surface-muted"
              >
                <MapPin aria-hidden="true" className="size-4 shrink-0 text-ink-soft" />
                <span className="min-w-0 truncate">{place.label}</span>
              </button>
            </li>
          ))}
        </ul>
      )}

      <p role="status" className={cn("ml-7 text-sm font-semibold text-danger", message && "mt-1")}>
        {message ?? ""}
      </p>
      {places.length > 0 && (
        <p className="mt-1 ml-7 text-xs text-subtle">
          Addresses from{" "}
          <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer" className="underline">
            OpenStreetMap
          </a>
        </p>
      )}
    </div>
  );
}
