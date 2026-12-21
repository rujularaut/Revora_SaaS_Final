import { FormEvent, useRef, useState } from "react";
import { Loader2, Star } from "lucide-react";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { messageOf } from "@/hooks/use-load";
import { ApiRequestError, apiClient } from "@/lib/api";
import type { LocationSummary, ManualSource, ReviewResponse } from "@/lib/contracts";
import { MANUAL_SOURCES } from "@/lib/reviews";

const fieldClass =
  "w-full rounded-xl border border-input bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary";
const labelClass = "block text-xs font-semibold text-muted-foreground mb-1";

const FIELD_NAMES: Record<string, string> = {
  location_id: "location",
  reviewer_name: "name",
  rating: "rating",
  text: "review text",
  review_date: "date",
  source: "source",
  not_from_google: "confirmation",
};

/** The server checks everything again. Its validation errors name the fields but are not written for people. */
function problemOf(err: unknown) {
  if (err instanceof ApiRequestError && err.code === "VALIDATION_ERROR" && Array.isArray(err.fields)) {
    const names = err.fields.map((f: { loc?: unknown[] }) => FIELD_NAMES[String(f.loc?.[f.loc.length - 1])]).filter(Boolean);
    if (names.length) return `Please check: ${[...new Set(names)].join(", ")}.`;
  }
  return messageOf(err);
}

function today() {
  const now = new Date();
  return [now.getFullYear(), now.getMonth() + 1, now.getDate()].map((n) => String(n).padStart(2, "0")).join("-");
}

interface ManualReviewFormProps {
  /** The review to change; without one, a new review is added. */
  review?: ReviewResponse;
  locations: LocationSummary[];
  onClose: () => void;
  onSaved: (review: ReviewResponse) => void;
}

export function ManualReviewForm({ review, locations, onClose, onSaved }: ManualReviewFormProps) {
  const usable = locations.filter((l) => l.in_plan !== false);
  const [locationId, setLocationId] = useState(String(review?.location_id ?? (usable.length === 1 ? usable[0].id : "")));
  const [name, setName] = useState(review?.reviewer_name ?? "");
  const [rating, setRating] = useState(review?.rating ?? 0);
  const [text, setText] = useState(review?.text ?? "");
  const [date, setDate] = useState(review ? (review.manual_date ?? "") : today());
  const [source, setSource] = useState<ManualSource | "">(review?.manual_source ?? "");
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const sending = useRef(false);
  // The same for every attempt of this form, so that a repeated request saves one review only.
  const requestId = useRef(crypto.randomUUID?.());

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (sending.current) return;
    if (!rating) {
      setProblem("Please choose a rating.");
      return;
    }
    sending.current = true;
    setBusy(true);
    setProblem(null);
    try {
      const saved = await apiClient<ReviewResponse>(review ? `/reviews/${review.id}` : "/reviews", {
        method: review ? "PUT" : "POST",
        data: {
          location_id: Number(locationId),
          reviewer_name: name.trim(),
          rating,
          text: text.trim(),
          review_date: date || null,
          source,
          not_from_google: confirmed,
          ...(review ? {} : { request_id: requestId.current }),
        },
      });
      onSaved(saved);
    } catch (err) {
      setProblem(problemOf(err));
      sending.current = false;
      setBusy(false);
    }
  };

  return (
    <Dialog open onOpenChange={(open) => !open && !busy && onClose()}>
      <DialogContent className="max-w-lg max-h-[90vh] overflow-y-auto rounded-3xl p-6">
        <DialogHeader>
          <DialogTitle className="font-serif text-xl">{review ? "Change review" : "Add a review"}</DialogTitle>
          <DialogDescription className="text-left">
            For feedback that a customer gave you directly. It is marked as added manually and is never sent to Google.
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={submit} className="space-y-4">
          <div className="grid sm:grid-cols-2 gap-4">
            <div>
              <label htmlFor="mr-name" className={labelClass}>Customer name</label>
              <input
                id="mr-name"
                required
                minLength={2}
                maxLength={255}
                value={name}
                onChange={(e) => setName(e.target.value)}
                className={fieldClass}
              />
            </div>
            <div>
              <label htmlFor="mr-location" className={labelClass}>Location</label>
              <select id="mr-location" required value={locationId} onChange={(e) => setLocationId(e.target.value)} className={fieldClass}>
                <option value="">Choose a location</option>
                {usable.map((l) => (
                  <option key={l.id} value={l.id}>{l.name}</option>
                ))}
              </select>
            </div>
          </div>

          <fieldset>
            <legend className={labelClass}>Rating</legend>
            <div className="flex gap-1">
              {[1, 2, 3, 4, 5].map((stars) => (
                <label key={stars} className="relative cursor-pointer rounded-md p-1 focus-within:ring-2 focus-within:ring-primary">
                  <input
                    type="radio"
                    name="rating"
                    value={stars}
                    checked={rating === stars}
                    onChange={() => setRating(stars)}
                    className="sr-only"
                    aria-label={`${stars} ${stars === 1 ? "star" : "stars"}`}
                  />
                  <Star className={`size-6 ${stars <= rating ? "fill-amber-400 text-amber-400" : "text-muted-foreground"}`} />
                </label>
              ))}
            </div>
          </fieldset>

          <div>
            <label htmlFor="mr-text" className={labelClass}>What the customer said (optional)</label>
            <textarea
              id="mr-text"
              rows={4}
              maxLength={5000}
              value={text}
              onChange={(e) => setText(e.target.value)}
              className={fieldClass}
            />
          </div>

          <div className="grid sm:grid-cols-2 gap-4">
            <div>
              <label htmlFor="mr-date" className={labelClass}>Date (empty if you do not know it)</label>
              <input
                id="mr-date"
                type="date"
                min="2000-01-01"
                max={today()}
                value={date}
                onChange={(e) => setDate(e.target.value)}
                className={fieldClass}
              />
            </div>
            <div>
              <label htmlFor="mr-source" className={labelClass}>How you received it</label>
              <select
                id="mr-source"
                required
                value={source}
                onChange={(e) => setSource(e.target.value as ManualSource | "")}
                className={fieldClass}
              >
                <option value="">Choose one</option>
                {Object.entries(MANUAL_SOURCES).map(([value, label]) => (
                  <option key={value} value={value}>{label}</option>
                ))}
              </select>
            </div>
          </div>

          <label className="flex items-start gap-2 rounded-xl bg-secondary/50 p-3 text-xs">
            <input type="checkbox" required checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} className="mt-0.5" />
            <span>
              I received this feedback myself. It is not copied from Google: Google reviews may only come in through the Google
              connection.
            </span>
          </label>

          {!review && (
            <p className="text-xs text-muted-foreground">
              AI drafts a reply for you to decide on. That can take a few seconds. If you turned WhatsApp alerts on, a negative review also sends you one.
            </p>
          )}
          {problem && <p role="alert" className="text-xs text-destructive">{problem}</p>}

          <div className="flex justify-end gap-2 pt-2 border-t border-border">
            <button
              type="button"
              onClick={onClose}
              disabled={busy}
              className="px-4 py-2 rounded-full border border-border text-xs font-medium hover:bg-muted disabled:opacity-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={busy}
              className="px-5 py-2 rounded-full bg-primary text-primary-foreground text-xs font-semibold inline-flex items-center gap-1.5 hover:opacity-90 disabled:opacity-50"
            >
              {busy && <Loader2 className="size-3.5 animate-spin" />}
              {busy ? (review ? "Saving..." : "Saving and writing a reply...") : review ? "Save changes" : "Add review"}
            </button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
