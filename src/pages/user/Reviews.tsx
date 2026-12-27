import { useCallback, useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { PageHeader } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { LoadState } from "@/components/dashboard/LoadState";
import { Pager } from "@/components/dashboard/Pager";
import { ManualReviewForm } from "@/components/reviews/ManualReviewForm";
import { ReviewDetail } from "@/components/reviews/ReviewDetail";
import {
  Bot,
  CheckCircle2,
  SkipForward,
  Search,
  MapPin,
  Star,
  CheckSquare,
  Square,
  Plus,
  RefreshCw,
  Loader2,
} from "lucide-react";
import { apiClient } from "@/lib/api";
import type {
  GoogleLink,
  GoogleReviewSyncResult,
  GoogleStatus,
  LocationSummary,
  ReviewPage,
  ReviewResponse,
} from "@/lib/contracts";
import { AT_GOOGLE, REPLY_STAGES } from "@/lib/reply-stage";
import { sourceLabel } from "@/lib/reviews";
import { messageOf, useLoad } from "@/hooks/use-load";
import { toast } from "sonner";

interface LocationOption extends LocationSummary {
  city: string;
}

const TABS = [
  { label: "All", stage: "" },
  { label: "Waiting for you", stage: "WAITING,EDITING" },
  { label: "Approved", stage: "APPROVED,EDITED" },
  { label: "Skipped", stage: "SKIPPED" },
  { label: "Pending at Google", stage: "UNCONFIRMED" },
  { label: "Rejected or failed", stage: "REJECTED,FAILED" },
  { label: "On Google", stage: "PUBLISHED,REPLIED_ON_GOOGLE" },
];
const FILTERS = ["stage", "search", "location_id", "rating", "source", "sentiment"];
const PAGE_SIZE = 8;
const REVIEW_REFRESH_INTERVAL_MS = 60_000;
const selectClass =
  "min-w-0 text-xs rounded-full border border-input bg-background px-3 py-1.5 focus:outline-none focus:ring-1 focus:ring-primary";

interface GoogleSyncOutcome {
  locationId: number;
  locationName: string;
  result?: GoogleReviewSyncResult;
  error?: string;
}

export default function Reviews() {
  // The filters live in the URL, so links from other pages and the back button work.
  const [searchParams, setSearchParams] = useSearchParams();
  const query = new URLSearchParams();
  for (const name of FILTERS) {
    const value = searchParams.get(name);
    if (value) query.set(name, value);
  }
  const filters = query.toString();
  const hasFilters = FILTERS.some((name) => Boolean(searchParams.get(name)));
  const page = Math.max(1, Number.parseInt(searchParams.get("page") ?? "", 10) || 1);
  if (page > 1) query.set("page", String(page));
  query.set("page_size", String(PAGE_SIZE));
  const path = `/reviews?${query}`;
  const load = useLoad<ReviewPage>(path);
  const { reload } = load;
  const locations = useLoad<LocationOption[]>("/locations");
  const google = useLoad<GoogleStatus>("/google/status");
  const { reload: reloadGoogle } = google;
  const googleData = google.data;

  const [active, setActive] = useState<ReviewResponse | null>(null);
  // "new", or the review that is being changed
  const [form, setForm] = useState<"new" | ReviewResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [selectedGoogleLocationIds, setSelectedGoogleLocationIds] = useState<number[]>([]);
  const [googleSyncingLocationId, setGoogleSyncingLocationId] = useState<number | null>(null);
  const [googleSyncOutcomes, setGoogleSyncOutcomes] = useState<GoogleSyncOutcome[]>([]);

  const eligibleGoogleLinks = (googleData?.links ?? []).filter(
    (link) => link.in_plan !== false && (link.review_sync_available ?? googleData?.review_sync_available)
  );
  const selectedGoogleLinks = eligibleGoogleLinks.filter((link) => selectedGoogleLocationIds.includes(link.location_id));

  useEffect(() => setSelectedIds([]), [path]);

  useEffect(() => {
    const availableIds = (googleData?.links ?? [])
      .filter((link) => link.in_plan !== false && (link.review_sync_available ?? googleData?.review_sync_available))
      .map((link) => link.location_id);
    setSelectedGoogleLocationIds((selected) => {
      const retained = selected.filter((id) => availableIds.includes(id));
      return retained.length ? retained : availableIds.length === 1 ? availableIds : [];
    });
  }, [googleData]);

  useEffect(() => {
    const availableLinks = (googleData?.links ?? [])
      .filter((link) => link.in_plan !== false && (link.review_sync_available ?? googleData?.review_sync_available));
    if (!availableLinks.length || googleData?.status !== "connected") return;
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") {
        reload();
        reloadGoogle();
      }
    }, REVIEW_REFRESH_INTERVAL_MS);
    return () => window.clearInterval(timer);
  }, [googleData, reloadGoogle, reload]);

  const setPage = useCallback(
    (number: number, replace = false) =>
      setSearchParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          if (number > 1) next.set("page", String(number));
          else next.delete("page");
          return next;
        },
        { replace }
      ),
    [setSearchParams]
  );

  const setParam = (name: string, value: string) =>
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      if (value) next.set(name, value);
      else next.delete(name);
      next.delete("page");
      return next;
    });

  // The page no longer exists, for example after its last review was deleted.
  const beyondTheEnd = page > 1 && load.data?.items.length === 0;
  useEffect(() => {
    if (beyondTheEnd) setPage(1, true);
  }, [beyondTheEnd, setPage]);

  // A link from the alerts opens its review, once. It need not be on this page of the inbox.
  const linkedId = searchParams.get("review");
  useEffect(() => {
    if (!linkedId) return;
    setSearchParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        next.delete("review");
        return next;
      },
      { replace: true }
    );
    if (!/^\d+$/.test(linkedId)) return;
    apiClient<ReviewResponse>(`/reviews/${linkedId}`).then(setActive, (err) => toast.error(messageOf(err)));
  }, [linkedId, setSearchParams]);

  const onSaved = (review: ReviewResponse) => {
    if (form === "new") {
      if (review.ai_status === "failed") toast.warning("Review added, but AI could not write a reply. You can try again.");
      else {
        toast.success("Review added.", {
          description: review.reply_stage === "APPROVED" ? "Its reply was approved automatically, as you set for this location." : undefined,
        });
      }
      if (page > 1) setPage(1);
    } else {
      toast.success("Review changed.", { description: review.ai_draft ? "The reply is still the one from before." : undefined });
    }
    setForm(null);
    setActive(review);
    reload();
  };

  const decideSelected = async (action: "YES" | "SKIP") => {
    setBusy(true);
    try {
      const result = await apiClient<{ message: string; updated: number }>("/reviews/bulk-action", {
        method: "POST",
        data: { review_ids: selectedIds, action },
      });
      if (result.updated) toast.success(result.message);
      else toast.warning(result.message);
      setSelectedIds([]);
      reload();
    } catch (err) {
      toast.error(messageOf(err));
    } finally {
      setBusy(false);
    }
  };

  const syncGoogleReviews = async () => {
    const outcomes: GoogleSyncOutcome[] = [];
    setGoogleSyncOutcomes([]);
    for (const link of selectedGoogleLinks) {
      setGoogleSyncingLocationId(link.location_id);
      try {
        const result = await apiClient<GoogleReviewSyncResult>(`/google/links/${link.location_id}/sync-reviews`, {
          method: "POST",
        });
        outcomes.push({
          locationId: link.location_id,
          locationName: link.location_name,
          result,
        });
      } catch (err) {
        outcomes.push({
          locationId: link.location_id,
          locationName: link.location_name,
          error: messageOf(err),
        });
      }
      setGoogleSyncOutcomes([...outcomes]);
    }
    setGoogleSyncingLocationId(null);
    await google.reload();
    if (page > 1) setPage(1);
    else reload();

    const imported = outcomes.reduce((total, outcome) => total + (outcome.result?.created ?? 0), 0);
    const updated = outcomes.reduce((total, outcome) => total + (outcome.result?.updated ?? 0), 0);
    const skipped = outcomes.reduce((total, outcome) => total + (outcome.result?.skipped ?? 0), 0);
    if (imported > 0) toast.success(`${imported} new Google review${imported === 1 ? "" : "s"} imported.`);
    else if (updated > 0) toast.success(`${updated} Google review${updated === 1 ? "" : "s"} updated.`);
    if (skipped > 0) toast.warning(`${skipped} new Google review${skipped === 1 ? " was" : "s were"} skipped because the plan allowance was reached.`);
    const failed = outcomes.find((outcome) => outcome.error);
    if (failed) toast.error(`${failed.locationName}: ${failed.error}`);
  };

  const stage = searchParams.get("stage") ?? "";
  const search = searchParams.get("search") ?? "";

  return (
    <>
      <PageHeader
        title="Reviews Inbox"
        subtitle="Read your reviews and decide on a reply. Approving saves it here; nothing is published to Google yet."
        actions={
          <button
            onClick={() => setForm("new")}
            disabled={!locations.data}
            className="rounded-full bg-primary text-primary-foreground px-4 py-2 text-xs font-medium inline-flex items-center gap-1.5 hover:opacity-90 transition disabled:opacity-50"
          >
            <Plus className="size-3.5" /> Add a review
          </button>
        }
      />

      <section className="card-soft p-4 mb-4 space-y-3" aria-labelledby="google-review-sync-heading">
        <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
          <div>
            <h2 id="google-review-sync-heading" className="font-serif text-lg">Google reviews</h2>
            <p className="text-xs text-muted-foreground mt-1">
              Import and refresh reviews from your linked Google Business Profile locations. Replies are never published.
            </p>
          </div>
          <button
            type="button"
            onClick={syncGoogleReviews}
            disabled={!selectedGoogleLinks.length || googleSyncingLocationId !== null || google.data?.status !== "connected"}
            className="shrink-0 rounded-full border border-border px-4 py-2 text-xs font-medium inline-flex items-center justify-center gap-2 hover:bg-muted disabled:opacity-50"
          >
            {googleSyncingLocationId !== null
              ? <Loader2 className="size-3.5 animate-spin" />
              : <RefreshCw className="size-3.5" />}
            {googleSyncingLocationId !== null ? "Syncing reviews..." : "Sync Google reviews"}
          </button>
        </div>

        {google.loading && <p className="text-xs text-muted-foreground">Checking Google connection and linked locations...</p>}
        {google.error && <p role="alert" className="text-xs text-destructive">Google sync status could not be loaded: {google.error}</p>}
        {google.data?.status === "not_connected" && (
          <p className="text-xs text-muted-foreground">
            Connect Google in <Link className="underline" to="/app/google">Google Business</Link> before syncing reviews.
          </p>
        )}
        {google.data?.status === "needs_reconnect" && (
          <p role="alert" className="text-xs text-destructive">Reconnect your Google account in Google Business before syncing.</p>
        )}
        {google.data?.status === "connected" && google.data.links.length === 0 && (
          <p className="text-xs text-muted-foreground">
            No Google locations are linked. Link one from <Link className="underline" to="/app/google">Google Business</Link>.
          </p>
        )}
        {google.data?.status === "connected" && google.data.links.length > 0 && (
          <div className="space-y-2 border-t border-border/60 pt-3">
            {google.data.links.map((link: GoogleLink) => {
              const eligible = eligibleGoogleLinks.some((item) => item.location_id === link.location_id);
              const syncing = googleSyncingLocationId === link.location_id || link.reviews_sync_state === "running";
              const outcome = googleSyncOutcomes.find((item) => item.locationId === link.location_id);
              const lastSync = link.reviews_synced_at ? new Date(link.reviews_synced_at).toLocaleString() : "Never synced";
              return (
                <div key={link.location_id} className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-2 text-xs">
                  <label className="flex items-start gap-2 min-w-0">
                    <input
                      type="checkbox"
                      aria-label={`Sync Google reviews for ${link.location_name}`}
                      checked={selectedGoogleLocationIds.includes(link.location_id)}
                      disabled={!eligible || googleSyncingLocationId !== null}
                      onChange={(event) => setSelectedGoogleLocationIds((selected) => (
                        event.target.checked
                          ? [...new Set([...selected, link.location_id])]
                          : selected.filter((id) => id !== link.location_id)
                      ))}
                    />
                    <span className="min-w-0">
                      <span className="font-medium">{link.location_name}</span>
                      <span className="block text-muted-foreground">Google: {link.google_title} · Last sync: {lastSync}</span>
                      {!eligible && link.in_plan !== false && (
                        <span className="block text-muted-foreground">Sync is not enabled for this location.</span>
                      )}
                      {link.in_plan === false && <span className="block text-muted-foreground">This location is paused by your plan and cannot be synced.</span>}
                      {link.reviews_sync_state === "partial" && (
                        <span className="block text-amber-700">Some new reviews were skipped because the plan allowance was reached.</span>
                      )}
                      {link.reviews_sync_state === "failed" && (
                        <span role="alert" className="block text-destructive">
                          Last sync failed{link.reviews_sync_error ? ` (${link.reviews_sync_error})` : ""}.
                        </span>
                      )}
                      {syncing && <span className="block text-primary">Synchronizing this location...</span>}
                    </span>
                  </label>
                  {outcome && (
                    <span
                      aria-live="polite"
                      className={`sm:text-right ${outcome.error ? "text-destructive" : "text-muted-foreground"}`}
                    >
                      {outcome.error
                        ? `Sync failed: ${outcome.error}`
                        : `${outcome.result?.created ?? 0} imported · ${outcome.result?.updated ?? 0} updated · ${outcome.result?.skipped ?? 0} skipped${outcome.result?.skipped_reason ? " (plan limit)" : ""}`}
                    </span>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </section>

      <div className="card-soft p-4 mb-4 space-y-3">
        <div className="flex items-center gap-1.5 overflow-x-auto pb-1">
          {TABS.map((tab) => (
            <button
              key={tab.label}
              aria-pressed={stage === tab.stage}
              onClick={() => setParam("stage", tab.stage)}
              className={`shrink-0 rounded-full px-3 py-1.5 text-xs font-medium transition ${
                stage === tab.stage ? "bg-primary text-primary-foreground shadow-xs" : "hover:bg-muted text-muted-foreground"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <div className="flex flex-col lg:flex-row gap-2 pt-3 border-t border-border/50">
          {/* The key empties or fills the field when the search is changed elsewhere. */}
          <form
            key={search}
            onSubmit={(e) => {
              e.preventDefault();
              setParam("search", String(new FormData(e.currentTarget).get("search") ?? "").trim());
            }}
            className="flex flex-1 items-center gap-2"
          >
            <div className="relative flex-1">
              <Search className="size-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
              <input
                name="search"
                aria-label="Search reviews"
                placeholder="Search reviewer name or review text..."
                defaultValue={search}
                className="w-full pl-8 pr-3 py-1.5 text-xs rounded-full border border-input bg-background focus:outline-none focus:ring-1 focus:ring-primary"
              />
            </div>
            <button
              type="submit"
              className="rounded-full bg-secondary text-secondary-foreground px-4 py-1.5 text-xs font-medium hover:bg-secondary/80 transition"
            >
              Search
            </button>
            {search && (
              <button type="button" onClick={() => setParam("search", "")} className="text-xs text-muted-foreground hover:text-foreground px-2">
                Clear
              </button>
            )}
          </form>
          <div className="grid grid-cols-2 lg:flex gap-2">
            <select
              aria-label="Location"
              value={searchParams.get("location_id") ?? ""}
              onChange={(e) => setParam("location_id", e.target.value)}
              className={selectClass}
            >
              <option value="">{locations.error ? "Locations could not be loaded" : "All locations"}</option>
              {(locations.data ?? []).map((loc) => (
                <option key={loc.id} value={loc.id}>
                  {loc.name} ({loc.city})
                </option>
              ))}
            </select>
            <select
              aria-label="Rating"
              value={searchParams.get("rating") ?? ""}
              onChange={(e) => setParam("rating", e.target.value)}
              className={selectClass}
            >
              <option value="">Any rating</option>
              {[5, 4, 3, 2, 1].map((n) => (
                <option key={n} value={n}>
                  {n} {n === 1 ? "star" : "stars"}
                </option>
              ))}
            </select>
            <select
              aria-label="Source"
              value={searchParams.get("source") ?? ""}
              onChange={(e) => setParam("source", e.target.value)}
              className={selectClass}
            >
              <option value="">Any source</option>
              <option value="google">Google</option>
              <option value="manual">Added manually</option>
            </select>
            {/* Google reviews get no sentiment: see backend/app/core/review_metrics.py. */}
            <select
              aria-label="Sentiment of manual reviews"
              value={searchParams.get("sentiment") ?? ""}
              onChange={(e) => setParam("sentiment", e.target.value)}
              className={selectClass}
            >
              <option value="">Any sentiment</option>
              {["Positive", "Neutral", "Negative"].map((s) => (
                <option key={s} value={s}>
                  {s} (manual reviews only)
                </option>
              ))}
            </select>
          </div>
          {hasFilters && (
            <button
              type="button"
              onClick={() => setSearchParams({})}
              className="shrink-0 rounded-full border border-border px-3 py-1.5 text-xs font-medium text-muted-foreground hover:bg-muted hover:text-foreground"
            >
              Reset filters
            </button>
          )}
        </div>
      </div>

      <LoadState load={load} loading="Loading reviews...">
        {(data) => {
          const visible = data.items;
          const selectable = visible.filter((r) => !AT_GOOGLE.includes(r.reply_stage)).map((r) => r.id);
          const allSelected = selectable.length > 0 && selectable.every((id) => selectedIds.includes(id));

          if (visible.length === 0) {
            return (
              <div className="card-soft text-center py-16 px-4 text-muted-foreground text-sm">
                <p>{filters ? "No reviews match your current filters." : "No reviews yet."}</p>
                {filters && (
                  <button onClick={() => setSearchParams({})} className="mt-3 underline hover:text-foreground">
                    Clear all filters
                  </button>
                )}
              </div>
            );
          }
          return (
            <>
              {selectedIds.length > 0 && (
                <div className="card-soft p-3 mb-4 bg-primary/5 border-primary/20 flex flex-wrap items-center justify-between gap-2">
                  <div className="text-xs font-medium">{selectedIds.length} selected</div>
                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => decideSelected("YES")}
                      disabled={busy}
                      className="px-3 py-1 bg-emerald-700 text-white rounded-full text-xs font-medium hover:bg-emerald-800 transition flex items-center gap-1 disabled:opacity-50"
                    >
                      <CheckCircle2 className="size-3" /> Approve replies
                    </button>
                    <button
                      onClick={() => decideSelected("SKIP")}
                      disabled={busy}
                      className="px-3 py-1 bg-muted hover:bg-muted/80 text-muted-foreground rounded-full text-xs font-medium transition flex items-center gap-1 disabled:opacity-50"
                    >
                      <SkipForward className="size-3" /> Skip
                    </button>
                  </div>
                </div>
              )}

              <div className="card-soft overflow-hidden">
                <div className="hidden md:grid grid-cols-12 gap-4 px-5 py-3 bg-muted/40 border-b border-border text-[11px] font-bold uppercase tracking-wider text-muted-foreground items-center">
                  <button
                    aria-label="Select all on this page"
                    aria-pressed={allSelected}
                    disabled={selectable.length === 0}
                    onClick={() =>
                      setSelectedIds((prev) =>
                        allSelected ? prev.filter((id) => !selectable.includes(id)) : [...new Set([...prev, ...selectable])]
                      )
                    }
                    className="col-span-1 justify-self-start hover:text-foreground disabled:opacity-40"
                  >
                    {allSelected ? <CheckSquare className="size-4 text-primary" /> : <Square className="size-4" />}
                  </button>
                  <div className="col-span-3">Reviewer</div>
                  <div className="col-span-3">Review</div>
                  <div className="col-span-2">Location</div>
                  <div className="col-span-1">Rating</div>
                  <div className="col-span-2 text-right">Reply</div>
                </div>

                <div className="divide-y divide-border/60">
                  {visible.map((r) => (
                    <div
                      key={r.id}
                      data-testid="review-row"
                      className="grid grid-cols-1 md:grid-cols-12 gap-3 md:gap-4 px-5 py-4 hover:bg-muted/20 transition items-center cursor-pointer"
                      onClick={() => setActive(r)}
                    >
                      <div className={selectable.includes(r.id) ? "md:col-span-1" : "hidden md:block md:col-span-1"}>
                        {selectable.includes(r.id) && (
                          <button
                            aria-label={`Select the review of ${r.reviewer_name}`}
                            aria-pressed={selectedIds.includes(r.id)}
                            onClick={(e) => {
                              e.stopPropagation();
                              setSelectedIds((prev) => (prev.includes(r.id) ? prev.filter((id) => id !== r.id) : [...prev, r.id]));
                            }}
                          >
                            {selectedIds.includes(r.id) ? (
                              <CheckSquare className="size-4 text-primary" />
                            ) : (
                              <Square className="size-4 text-muted-foreground" />
                            )}
                          </button>
                        )}
                      </div>

                      <div className="md:col-span-3 flex items-center gap-3 min-w-0">
                        <div className="size-9 rounded-full bg-primary/10 text-primary font-bold flex items-center justify-center text-xs shrink-0">
                          {r.avatar_initials || r.reviewer_name.slice(0, 2).toUpperCase()}
                        </div>
                        <div className="min-w-0">
                          <button className="block max-w-full font-medium text-xs text-foreground truncate text-left hover:underline">
                            {r.reviewer_name}
                          </button>
                          <div className="text-[11px] text-muted-foreground">
                            {r.review_date} · {sourceLabel(r)}
                            {r.sentiment && ` · ${r.sentiment}`}
                          </div>
                        </div>
                      </div>

                      <div className="md:col-span-3 min-w-0">
                        <p className="text-xs text-muted-foreground line-clamp-2">
                          {r.text || <span className="italic">(No comment left)</span>}
                        </p>
                        {r.ai_draft && (
                          <div className="text-[11px] text-primary/80 mt-0.5 flex items-center gap-1 min-w-0">
                            <Bot className="size-3 shrink-0" /> <span className="truncate">{r.ai_draft}</span>
                          </div>
                        )}
                        {!r.ai_draft && r.ai_status === "failed" && (
                          <div className="text-[11px] text-destructive mt-0.5">AI could not write a reply</div>
                        )}
                      </div>

                      <div className="md:col-span-2 text-xs text-muted-foreground flex items-center gap-1 min-w-0">
                        <MapPin className="size-3 shrink-0" />
                        <span className="truncate">{r.location_name || "—"}</span>
                      </div>

                      <div className="md:col-span-1 flex items-center gap-1 text-xs font-semibold">
                        <Star className="size-3.5 fill-amber-400 text-amber-400 shrink-0" /> {r.rating}
                      </div>

                      <div className="md:col-span-2 md:text-right">
                        <StatusBadge tone={REPLY_STAGES[r.reply_stage].tone}>{REPLY_STAGES[r.reply_stage].label}</StatusBadge>
                      </div>
                    </div>
                  ))}
                </div>

                <Pager data={data} noun="reviews" onPage={setPage} className="border-t border-border bg-muted/20" />
              </div>
            </>
          );
        }}
      </LoadState>

      {active && !form && (
        <ReviewDetail key={active.id} review={active} onClose={() => setActive(null)} onChanged={reload} onEdit={() => setForm(active)} />
      )}
      {form && (
        <ManualReviewForm
          review={form === "new" ? undefined : form}
          locations={locations.data ?? []}
          onClose={() => setForm(null)}
          onSaved={onSaved}
        />
      )}
    </>
  );
}
