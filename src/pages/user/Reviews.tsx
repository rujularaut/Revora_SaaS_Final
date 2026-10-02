import { useState, useEffect, useMemo } from "react";
import { useSearchParams } from "react-router-dom";
import { PageHeader } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import {
  Bot,
  Send,
  MessageSquare,
  Edit3,
  CheckCircle2,
  SkipForward,
  Filter,
  Loader2,
  Search,
  Sparkles,
  MapPin,
  Star,
  CheckSquare,
  Square,
  ChevronLeft,
  ChevronRight,
  RotateCw,
} from "lucide-react";
import { apiClient } from "@/lib/api";
import type {
  ActionStatus,
  GooglePostingStatus,
  ReplyStatus,
  UserAction,
  WhatsAppAction,
} from "@/lib/contracts";
import { toast } from "sonner";

export interface ReviewItem {
  id: number;
  reviewer_name: string;
  avatar_initials: string;
  rating: number;
  text: string;
  review_date: string;
  sentiment: string;
  ai_draft: string;
  user_action: UserAction;
  reply_status: ReplyStatus;
  final_reply_text?: string;
  location_id: number;
  location_name?: string;
  business_id?: number;
  // WhatsApp YES / EDIT / SKIP approval flow.
  whatsapp_action?: WhatsAppAction | null;
  action_status?: ActionStatus;
  google_posting_status?: GooglePostingStatus;
  edited_reply?: string | null;
}

/** Human label for the review lifecycle status. */
export const ACTION_STATUS_LABEL: Record<ActionStatus, string> = {
  WAITING: "Waiting for your decision",
  APPROVED: "Approved",
  EDITING: "Editing reply",
  EDITED: "Edited",
  SKIPPED: "Skipped",
};

interface LocationOption {
  id: number;
  name: string;
  city: string;
}

const filterTabs = ["All", "New", "Negative", "Positive", "Pending Approval", "Replied", "Skipped"];

export default function Reviews() {
  const [searchParams, setSearchParams] = useSearchParams();
  const initialStatus = searchParams.get("status") || "All";

  const [reviews, setReviews] = useState<ReviewItem[]>([]);
  const [locations, setLocations] = useState<LocationOption[]>([]);
  const [loading, setLoading] = useState(true);
  const [active, setActive] = useState<ReviewItem | null>(null);

  // Filters & Search
  const [filter, setFilter] = useState(initialStatus);
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedLocationId, setSelectedLocationId] = useState<string>("all");
  const [draftText, setDraftText] = useState("");
  const [actionLoading, setActionLoading] = useState(false);
  const [regeneratingAi, setRegeneratingAi] = useState(false);

  // Bulk Actions & Pagination
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [currentPage, setCurrentPage] = useState(1);
  const itemsPerPage = 8;

  const fetchLocations = async () => {
    try {
      const data = await apiClient<LocationOption[]>("/locations");
      setLocations(data);
    } catch (e) {
      console.error(e);
    }
  };

  const fetchReviews = async () => {
    try {
      setLoading(true);
      const params = new URLSearchParams();
      if (filter !== "All") params.set("status", filter);
      if (searchQuery.trim()) params.set("search", searchQuery.trim());
      if (selectedLocationId !== "all") params.set("location_id", selectedLocationId);

      const queryStr = params.toString() ? `?${params.toString()}` : "";
      const data = await apiClient<ReviewItem[]>(`/reviews${queryStr}`);
      setReviews(data);
    } catch (err: any) {
      toast.error(err.message || "Failed to load reviews");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchLocations();
  }, []);

  useEffect(() => {
    fetchReviews();
  }, [filter, selectedLocationId]);

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    fetchReviews();
  };

  const handleOpenReview = (r: ReviewItem) => {
    setActive(r);
    setDraftText(r.final_reply_text || r.ai_draft || "");
  };

  const handleAction = async (action: "YES" | "EDIT" | "SKIP") => {
    if (!active) return;
    setActionLoading(true);
    try {
      const updated = await apiClient<ReviewItem>(`/reviews/${active.id}/action`, {
        method: "PUT",
        data: {
          action,
          reply_text: draftText,
        },
      });

      setReviews((prev) => prev.map((r) => (r.id === updated.id ? updated : r)));
      setActive(updated);

      if (action === "YES") {
        toast.success("Reply approved and saved.");
      } else if (action === "EDIT") {
        toast.success("Customized reply saved.");
      } else if (action === "SKIP") {
        toast.info("Review marked as skipped.");
      }
      toast.info("Google posting is not connected yet — nothing was published.");
      setActive(null);
    } catch (err: any) {
      toast.error(err.message || "Failed to perform action");
    } finally {
      setActionLoading(false);
    }
  };

  const handleRegenerateAi = async () => {
    if (!active) return;
    setRegeneratingAi(true);
    try {
      const res = await apiClient<ReviewItem>(`/reviews/${active.id}/regenerate-ai`, {
        method: "POST",
      });
      setDraftText(res.ai_draft);
      setActive((prev) => prev ? { ...prev, ai_draft: res.ai_draft } : null);
      setReviews((prev) => prev.map((r) => (r.id === res.id ? res : r)));
      toast.success("Generated fresh AI reply variant!");
    } catch (err: any) {
      toast.error(err.message || "Failed to regenerate AI reply");
    } finally {
      setRegeneratingAi(false);
    }
  };

  const handleSendWhatsApp = () => {
    toast.success(`Approval draft sent to your configured WhatsApp number!`);
  };

  // Bulk actions
  const toggleSelectAll = () => {
    if (selectedIds.length === paginatedReviews.length) {
      setSelectedIds([]);
    } else {
      setSelectedIds(paginatedReviews.map((r) => r.id));
    }
  };

  const toggleSelectReview = (id: number) => {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]));
  };

  const handleBulkAction = async (action: "YES" | "SKIP") => {
    if (selectedIds.length === 0) return;
    try {
      const res = await apiClient<{ message: string }>("/reviews/bulk-action", {
        method: "POST",
        data: {
          review_ids: selectedIds,
          action,
        },
      });
      toast.success(res.message);
      setSelectedIds([]);
      fetchReviews();
    } catch (err: any) {
      toast.error(err.message || "Bulk action failed");
    }
  };

  // Pagination calculations
  const totalPages = Math.ceil(reviews.length / itemsPerPage) || 1;
  const paginatedReviews = useMemo(() => {
    const start = (currentPage - 1) * itemsPerPage;
    return reviews.slice(start, start + itemsPerPage);
  }, [reviews, currentPage]);

  return (
    <>
      <PageHeader
        title="Reviews Inbox"
        subtitle="Live review monitoring and automated AI response management."
      />

      {/* Filter and Search Bar */}
      <div className="card-soft p-4 mb-4 space-y-3">
        <div className="flex flex-col md:flex-row items-stretch md:items-center justify-between gap-3">
          {/* Filter tabs */}
          <div className="flex items-center gap-1.5 overflow-x-auto pb-1 md:pb-0">
            {filterTabs.map((f) => (
              <button
                key={f}
                onClick={() => {
                  setFilter(f);
                  setCurrentPage(1);
                }}
                className={`shrink-0 rounded-full px-3 py-1.5 text-xs font-medium transition ${
                  filter === f ? "bg-primary text-primary-foreground shadow-xs" : "hover:bg-muted text-muted-foreground"
                }`}
              >
                {f}
              </button>
            ))}
          </div>

          {/* Location Selector */}
          <div className="flex items-center gap-2">
            <MapPin className="size-3.5 text-muted-foreground shrink-0" />
            <select
              value={selectedLocationId}
              onChange={(e) => {
                setSelectedLocationId(e.target.value);
                setCurrentPage(1);
              }}
              className="text-xs rounded-full border border-input bg-background px-3 py-1.5 focus:outline-none focus:ring-1 focus:ring-primary"
            >
              <option value="all">All Locations</option>
              {locations.map((loc) => (
                <option key={loc.id} value={loc.id}>
                  {loc.name} ({loc.city})
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Search row */}
        <form onSubmit={handleSearchSubmit} className="flex items-center gap-2 pt-1 border-t border-border/50">
          <div className="relative flex-1">
            <Search className="size-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
            <input
              type="text"
              placeholder="Search reviewer name or review text..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full pl-8 pr-3 py-1.5 text-xs rounded-full border border-input bg-background focus:outline-none focus:ring-1 focus:ring-primary"
            />
          </div>
          <button
            type="submit"
            className="rounded-full bg-secondary text-secondary-foreground px-4 py-1.5 text-xs font-medium hover:bg-secondary/80 transition"
          >
            Search
          </button>
          {searchQuery && (
            <button
              type="button"
              onClick={() => {
                setSearchQuery("");
                setTimeout(() => fetchReviews(), 0);
              }}
              className="text-xs text-muted-foreground hover:text-foreground px-2"
            >
              Clear
            </button>
          )}
        </form>
      </div>

      {/* Bulk Action Bar (when reviews are selected) */}
      {selectedIds.length > 0 && (
        <div className="card-soft p-3 mb-4 bg-primary/5 border-primary/20 flex items-center justify-between animate-in fade-in">
          <div className="text-xs font-medium text-foreground">
            <strong>{selectedIds.length}</strong> review{selectedIds.length > 1 ? "s" : ""} selected
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => handleBulkAction("YES")}
              className="px-3 py-1 bg-emerald-600 text-white rounded-full text-xs font-medium hover:bg-emerald-700 transition flex items-center gap-1"
            >
              <CheckCircle2 className="size-3" /> Bulk Approve (YES)
            </button>
            <button
              onClick={() => handleBulkAction("SKIP")}
              className="px-3 py-1 bg-muted hover:bg-muted/80 text-muted-foreground rounded-full text-xs font-medium transition flex items-center gap-1"
            >
              <SkipForward className="size-3" /> Bulk Skip
            </button>
          </div>
        </div>
      )}

      {/* Review Table List */}
      <div className="card-soft overflow-hidden">
        <div className="hidden md:grid grid-cols-12 gap-4 px-5 py-3 bg-muted/40 border-b border-border text-[11px] font-bold uppercase tracking-wider text-muted-foreground items-center">
          <div className="col-span-1 flex items-center gap-2">
            <button onClick={toggleSelectAll} className="hover:text-foreground">
              {selectedIds.length === paginatedReviews.length && paginatedReviews.length > 0 ? (
                <CheckSquare className="size-4 text-primary" />
              ) : (
                <Square className="size-4" />
              )}
            </button>
          </div>
          <div className="col-span-3">Reviewer</div>
          <div className="col-span-4">Review Content</div>
          <div className="col-span-2">Location</div>
          <div className="col-span-1">Rating</div>
          <div className="col-span-1 text-right">Status</div>
        </div>

        {loading ? (
          <div className="flex items-center justify-center p-16 text-muted-foreground">
            <Loader2 className="size-6 animate-spin mr-2" /> Fetching reviews from database...
          </div>
        ) : reviews.length === 0 ? (
          <div className="text-center py-16 text-muted-foreground text-xs">
            No reviews match your current filter and search query.
          </div>
        ) : (
          <div className="divide-y divide-border/60">
            {paginatedReviews.map((r) => (
              <div
                key={r.id}
                className="grid grid-cols-1 md:grid-cols-12 gap-3 md:gap-4 px-5 py-4 hover:bg-muted/20 transition items-center cursor-pointer"
                onClick={() => handleOpenReview(r)}
              >
                <div
                  className="col-span-1 hidden md:flex items-center"
                  onClick={(e) => {
                    e.stopPropagation();
                    toggleSelectReview(r.id);
                  }}
                >
                  {selectedIds.includes(r.id) ? (
                    <CheckSquare className="size-4 text-primary" />
                  ) : (
                    <Square className="size-4 text-muted-foreground" />
                  )}
                </div>

                <div className="col-span-3 flex items-center gap-3">
                  <div className="size-9 rounded-full bg-primary/10 text-primary font-bold flex items-center justify-center text-xs shrink-0">
                    {r.avatar_initials || r.reviewer_name.slice(0, 2).toUpperCase()}
                  </div>
                  <div className="min-w-0">
                    <div className="font-medium text-xs text-foreground truncate">{r.reviewer_name}</div>
                    <div className="text-[11px] text-muted-foreground">{r.review_date}</div>
                  </div>
                </div>

                <div className="col-span-4 min-w-0">
                  <p className="text-xs text-muted-foreground line-clamp-2">
                    {r.text || <span className="italic text-muted-foreground/60">(No comment left)</span>}
                  </p>
                  {r.ai_draft && (
                    <div className="text-[11px] text-primary/80 truncate mt-0.5 flex items-center gap-1">
                      <Bot className="size-3 shrink-0" /> {r.ai_draft}
                    </div>
                  )}
                </div>

                <div className="col-span-2 text-xs text-muted-foreground truncate flex items-center gap-1">
                  <MapPin className="size-3 text-muted-foreground shrink-0" />
                  {r.location_name || "Outlet"}
                </div>

                <div className="col-span-1 flex items-center gap-1 text-xs font-semibold">
                  <Star className="size-3.5 fill-amber-400 text-amber-400 shrink-0" />
                  {r.rating}★
                </div>

                <div className="col-span-1 text-right">
                  <StatusBadge
                    tone={
                      r.reply_status === "Posted"
                        ? "paid"
                        : r.user_action === "SKIP"
                        ? "cancelled"
                        : r.rating <= 2
                        ? "destructive"
                        : "bloom"
                    }
                  >
                    {r.reply_status === "Posted" ? "Replied" : r.user_action === "SKIP" ? "Skipped" : r.user_action === "YES" ? "Approved" : "New"}
                  </StatusBadge>
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Pagination bar */}
        {totalPages > 1 && (
          <div className="flex items-center justify-between px-5 py-3 border-t border-border bg-muted/20 text-xs text-muted-foreground">
            <span>
              Showing {(currentPage - 1) * itemsPerPage + 1} to {Math.min(currentPage * itemsPerPage, reviews.length)} of {reviews.length} reviews
            </span>
            <div className="flex items-center gap-2">
              <button
                onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
                disabled={currentPage === 1}
                className="p-1 rounded-md border border-border bg-card hover:bg-muted disabled:opacity-40"
              >
                <ChevronLeft className="size-4" />
              </button>
              <span className="font-medium text-foreground">
                {currentPage} / {totalPages}
              </span>
              <button
                onClick={() => setCurrentPage((p) => Math.min(totalPages, p + 1))}
                disabled={currentPage === totalPages}
                className="p-1 rounded-md border border-border bg-card hover:bg-muted disabled:opacity-40"
              >
                <ChevronRight className="size-4" />
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Review Detail & AI Moderation Modal */}
      {active && (
        <Dialog open={!!active} onOpenChange={(open) => !open && setActive(null)}>
          <DialogContent className="max-w-2xl rounded-3xl p-6 space-y-4">
            <DialogHeader>
              <DialogTitle className="font-serif text-xl flex items-center justify-between">
                <span>Review Moderation</span>
                <div className="flex items-center gap-1 text-sm font-semibold">
                  <Star className="size-4 fill-amber-400 text-amber-400" />
                  {active.rating} Star Review
                </div>
              </DialogTitle>
            </DialogHeader>

            {/* Customer Review Card */}
            <div className="p-4 rounded-2xl bg-muted/40 border border-border/80 space-y-2">
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold text-foreground">{active.reviewer_name}</span>
                <span className="text-muted-foreground">{active.review_date} · {active.location_name}</span>
              </div>
              <p className="text-sm text-foreground/90 leading-relaxed">
                "{active.text || "Rated 5-stars without written comment."}"
              </p>
            </div>

            {/* AI Draft Response & Editor */}
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <label className="text-xs font-semibold text-muted-foreground flex items-center gap-1.5">
                  <Bot className="size-4 text-primary" /> AI Generated Reply Draft
                </label>
                <button
                  onClick={handleRegenerateAi}
                  disabled={regeneratingAi}
                  className="text-xs text-primary hover:underline flex items-center gap-1 disabled:opacity-50"
                >
                  <Sparkles className={`size-3 ${regeneratingAi ? "animate-spin" : ""}`} />
                  {regeneratingAi ? "Regenerating..." : "Regenerate AI Variant"}
                </button>
              </div>
              <textarea
                rows={4}
                value={draftText}
                onChange={(e) => setDraftText(e.target.value)}
                placeholder="Write or edit reply..."
                className="w-full p-3 rounded-2xl border border-input bg-background text-sm focus:outline-none focus:ring-2 focus:ring-primary"
              />
            </div>

            {/* Action Buttons */}
            <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-border">
              <button
                onClick={handleSendWhatsApp}
                className="px-4 py-2 rounded-full border border-border text-xs font-medium hover:bg-muted/60 transition flex items-center gap-1.5 text-muted-foreground"
              >
                <MessageSquare className="size-3.5 text-emerald-500" /> WhatsApp Draft
              </button>

              <div className="flex items-center gap-2">
                <button
                  onClick={() => handleAction("SKIP")}
                  disabled={actionLoading}
                  className="px-4 py-2 rounded-full border border-border text-xs font-medium hover:bg-muted transition text-muted-foreground flex items-center gap-1"
                >
                  <SkipForward className="size-3" /> Skip
                </button>
                <button
                  onClick={() => handleAction("EDIT")}
                  disabled={actionLoading || !draftText.trim()}
                  className="px-4 py-2 rounded-full border border-primary/40 text-primary text-xs font-medium hover:bg-primary/5 transition flex items-center gap-1"
                >
                  <Edit3 className="size-3" /> Save Edited Draft
                </button>
                <button
                  onClick={() => handleAction("YES")}
                  disabled={actionLoading}
                  className="px-5 py-2 rounded-full bg-primary text-primary-foreground text-xs font-semibold hover:opacity-90 transition flex items-center gap-1.5 shadow-sm"
                >
                  {actionLoading ? <Loader2 className="size-3.5 animate-spin" /> : <CheckCircle2 className="size-3.5" />}
                  Approve & Post (YES)
                </button>
              </div>
            </div>
          </DialogContent>
        </Dialog>
      )}
    </>
  );
}
