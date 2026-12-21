import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { PageHeader } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { LoadState } from "@/components/dashboard/LoadState";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import {
  Bot,
  CheckCircle2,
  SkipForward,
  Loader2,
  Search,
  Sparkles,
  MapPin,
  Star,
  CheckSquare,
  Square,
  ChevronLeft,
  ChevronRight,
} from "lucide-react";
import { apiClient } from "@/lib/api";
import type { ReviewResponse } from "@/lib/contracts";
import { AT_GOOGLE, NOT_PUBLISHED, REPLY_STAGES } from "@/lib/reply-stage";
import { messageOf, useLoad } from "@/hooks/use-load";
import { toast } from "sonner";

interface LocationOption {
  id: number;
  name: string;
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
const FILTERS = ["stage", "search", "location_id", "sentiment"];
const PAGE_SIZE = 8;
const selectClass =
  "min-w-0 flex-1 text-xs rounded-full border border-input bg-background px-3 py-1.5 focus:outline-none focus:ring-1 focus:ring-primary";

function draftLabel(review: ReviewResponse) {
  if (!review.ai_draft) return "Your reply";
  if (review.reply_stage === "EDITED") return "Your approved reply";
  return review.ai_status === "fallback" ? "Standard template (AI was not available)" : "Suggested reply";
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
  const path = filters ? `/reviews?${filters}` : "/reviews";
  const load = useLoad<ReviewResponse[]>(path);
  const { reload } = load;
  const locations = useLoad<LocationOption[]>("/locations");

  const [active, setActive] = useState<ReviewResponse | null>(null);
  const [draftText, setDraftText] = useState("");
  const [busy, setBusy] = useState<"decision" | "draft" | "bulk" | null>(null);
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [requestedPage, setRequestedPage] = useState(1);

  useEffect(() => {
    setRequestedPage(1);
    setSelectedIds([]);
  }, [path]);

  const setParam = (name: string, value: string) =>
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      if (value) next.set(name, value);
      else next.delete(name);
      return next;
    });

  const open = (review: ReviewResponse) => {
    setActive(review);
    setDraftText(review.final_reply_text || review.ai_draft || "");
  };

  // A link from the alerts opens its review, once.
  const linkedId = searchParams.get("review");
  useEffect(() => {
    if (!linkedId || !load.data) return;
    const linked = load.data.find((r) => String(r.id) === linkedId);
    if (linked) open(linked);
    setSearchParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        next.delete("review");
        return next;
      },
      { replace: true }
    );
  }, [linkedId, load.data, setSearchParams]);

  const decide = async (decision: "APPROVE" | "SKIP") => {
    if (!active) return;
    const text = draftText.trim();
    const action = decision === "SKIP" ? "SKIP" : text === (active.ai_draft || "").trim() ? "YES" : "EDIT";
    setBusy("decision");
    try {
      await apiClient(`/reviews/${active.id}/action`, {
        method: "PUT",
        data: action === "SKIP" ? { action } : { action, reply_text: text },
      });
      if (action === "SKIP") toast.info("Review skipped.");
      else toast.success("Reply approved and saved in TickReply.", { description: active.from_google ? NOT_PUBLISHED : undefined });
      setActive(null);
      reload();
    } catch (err) {
      toast.error(messageOf(err));
    } finally {
      setBusy(null);
    }
  };

  const suggestAnother = async () => {
    if (!active) return;
    setBusy("draft");
    try {
      const updated = await apiClient<ReviewResponse>(`/reviews/${active.id}/regenerate-ai`, { method: "POST" });
      setDraftText(updated.ai_draft);
      setActive(updated);
      if (updated.ai_status === "fallback") toast.warning("AI is not available right now. This is a standard template.");
      else toast.success("New suggestion written by AI.");
      reload();
    } catch (err) {
      toast.error(messageOf(err));
    } finally {
      setBusy(null);
    }
  };

  const decideSelected = async (action: "YES" | "SKIP") => {
    setBusy("bulk");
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
      setBusy(null);
    }
  };

  const stage = searchParams.get("stage") ?? "";
  const search = searchParams.get("search") ?? "";

  return (
    <>
      <PageHeader
        title="Reviews Inbox"
        subtitle="Read your reviews and decide on a reply. Approving saves it here; nothing is published to Google yet."
      />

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
          <div className="flex gap-2">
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
        </div>
      </div>

      <LoadState load={load} loading="Loading reviews...">
        {(reviews) => {
          const pages = Math.max(1, Math.ceil(reviews.length / PAGE_SIZE));
          const page = Math.min(requestedPage, pages);
          const visible = reviews.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);
          const selectable = visible.filter((r) => !AT_GOOGLE.includes(r.reply_stage)).map((r) => r.id);
          const allSelected = selectable.length > 0 && selectable.every((id) => selectedIds.includes(id));
          // The number of Google reviews is a total, and those are unavailable.
          const countable = !reviews.some((r) => r.from_google);

          if (reviews.length === 0) {
            return (
              <div className="card-soft text-center py-16 text-muted-foreground text-sm">
                {filters ? "No reviews match your current filters." : "No reviews yet."}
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
                      disabled={busy !== null}
                      className="px-3 py-1 bg-emerald-700 text-white rounded-full text-xs font-medium hover:bg-emerald-800 transition flex items-center gap-1 disabled:opacity-50"
                    >
                      <CheckCircle2 className="size-3" /> Approve replies
                    </button>
                    <button
                      onClick={() => decideSelected("SKIP")}
                      disabled={busy !== null}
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
                      onClick={() => open(r)}
                    >
                      <div className="col-span-1 hidden md:block">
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
                            {r.review_date} · {r.from_google ? "Google" : "Added manually"}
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

                {pages > 1 && (
                  <div className="flex items-center justify-between px-5 py-3 border-t border-border bg-muted/20 text-xs text-muted-foreground">
                    <span>
                      {countable
                        ? `Showing ${(page - 1) * PAGE_SIZE + 1} to ${Math.min(page * PAGE_SIZE, reviews.length)} of ${reviews.length} reviews`
                        : `Page ${page}`}
                    </span>
                    <div className="flex items-center gap-2">
                      <button
                        aria-label="Previous page"
                        onClick={() => setRequestedPage(page - 1)}
                        disabled={page === 1}
                        className="p-1 rounded-md border border-border bg-card hover:bg-muted disabled:opacity-40"
                      >
                        <ChevronLeft className="size-4" />
                      </button>
                      {countable && (
                        <span className="font-medium text-foreground">
                          {page} / {pages}
                        </span>
                      )}
                      <button
                        aria-label="Next page"
                        onClick={() => setRequestedPage(page + 1)}
                        disabled={page === pages}
                        className="p-1 rounded-md border border-border bg-card hover:bg-muted disabled:opacity-40"
                      >
                        <ChevronRight className="size-4" />
                      </button>
                    </div>
                  </div>
                )}
              </div>
            </>
          );
        }}
      </LoadState>

      {active && (
        <Dialog open onOpenChange={(isOpen) => !isOpen && setActive(null)}>
          <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto rounded-3xl p-6">
            <DialogHeader>
              <DialogTitle className="font-serif text-xl flex flex-wrap items-center gap-3 pr-6">
                Review
                <span className="flex items-center gap-1 text-sm font-semibold font-sans">
                  <Star className="size-4 fill-amber-400 text-amber-400" /> {active.rating}
                </span>
                <StatusBadge tone={REPLY_STAGES[active.reply_stage].tone} className="font-sans">
                  {REPLY_STAGES[active.reply_stage].label}
                </StatusBadge>
              </DialogTitle>
              <DialogDescription className="text-left">{REPLY_STAGES[active.reply_stage].note}</DialogDescription>
            </DialogHeader>

            <div className="p-4 rounded-2xl bg-muted/40 border border-border/80 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-x-4 text-xs">
                <span className="font-semibold text-foreground">{active.reviewer_name}</span>
                <span className="text-muted-foreground">
                  {active.review_date} · {active.location_name}
                </span>
              </div>
              <p className="text-sm text-foreground/90 leading-relaxed whitespace-pre-wrap">
                {active.text || <span className="italic text-muted-foreground">No written comment.</span>}
              </p>
            </div>

            {active.google_reply_text && (
              <div className="p-4 rounded-2xl border border-border/80 space-y-1">
                <div className="text-xs font-semibold text-muted-foreground">Reply at Google</div>
                <p className="text-sm whitespace-pre-wrap">{active.google_reply_text}</p>
              </div>
            )}

            {!AT_GOOGLE.includes(active.reply_stage) && (
              <>
                <div className="space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <label htmlFor="reply" className="text-xs font-semibold text-muted-foreground flex items-center gap-1.5">
                      <Bot className="size-4 text-primary" /> {draftLabel(active)}
                    </label>
                    {/* The server refuses it too, until Google has answered. */}
                    {active.from_google ? (
                      <span className="text-xs text-muted-foreground">AI suggestions are not available for Google reviews</span>
                    ) : (
                      <button
                        onClick={suggestAnother}
                        disabled={busy !== null}
                        className="text-xs text-primary hover:underline flex items-center gap-1 disabled:opacity-50"
                      >
                        <Sparkles className={`size-3 ${busy === "draft" ? "animate-spin" : ""}`} />
                        {busy === "draft" ? "Writing..." : "Suggest a reply with AI"}
                      </button>
                    )}
                  </div>
                  <textarea
                    id="reply"
                    rows={4}
                    value={draftText}
                    onChange={(e) => setDraftText(e.target.value)}
                    placeholder="Write a reply..."
                    className="w-full p-3 rounded-2xl border border-input bg-background text-sm focus:outline-none focus:ring-2 focus:ring-primary"
                  />
                  <p className="text-xs text-muted-foreground">
                    Approving saves the reply in TickReply. {active.from_google && NOT_PUBLISHED}
                  </p>
                </div>

                <div className="flex flex-wrap items-center justify-end gap-2 pt-2 border-t border-border">
                  <button
                    onClick={() => decide("SKIP")}
                    disabled={busy !== null}
                    className="px-4 py-2 rounded-full border border-border text-xs font-medium hover:bg-muted transition text-muted-foreground flex items-center gap-1 disabled:opacity-50"
                  >
                    <SkipForward className="size-3" /> Skip
                  </button>
                  <button
                    onClick={() => decide("APPROVE")}
                    disabled={busy !== null || !draftText.trim()}
                    className="px-5 py-2 rounded-full bg-primary text-primary-foreground text-xs font-semibold hover:opacity-90 transition flex items-center gap-1.5 shadow-sm disabled:opacity-50"
                  >
                    {busy === "decision" ? <Loader2 className="size-3.5 animate-spin" /> : <CheckCircle2 className="size-3.5" />}
                    Approve reply
                  </button>
                </div>
              </>
            )}
          </DialogContent>
        </Dialog>
      )}
    </>
  );
}
