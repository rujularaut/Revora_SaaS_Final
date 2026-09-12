import { useState, useEffect } from "react";
import { PageHeader } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Bot, Send, MessageSquare, Edit3, CheckCircle2, SkipForward, Filter, Loader2 } from "lucide-react";
import { apiClient } from "@/lib/api";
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
  owner_action: string;
  reply_status: string;
  final_reply_text?: string;
  location_id: number;
  location_name?: string;
}

const filters = ["All", "New", "Negative", "Positive", "Pending Approval", "Replied", "Skipped"];

export default function Reviews() {
  const [reviews, setReviews] = useState<ReviewItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [active, setActive] = useState<ReviewItem | null>(null);
  const [filter, setFilter] = useState("All");
  const [draftText, setDraftText] = useState("");
  const [actionLoading, setActionLoading] = useState(false);

  const fetchReviews = async (selectedFilter = filter) => {
    try {
      setLoading(true);
      let query = "";
      if (selectedFilter !== "All") {
        query = `?status=${encodeURIComponent(selectedFilter)}`;
      }
      const data = await apiClient<ReviewItem[]>(`/reviews${query}`);
      setReviews(data);
    } catch (err: any) {
      toast.error(err.message || "Failed to load reviews");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchReviews(filter);
  }, [filter]);

  const handleOpenReview = (r: ReviewItem) => {
    setActive(r);
    setDraftText(r.ai_draft || "");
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
        toast.success("Reply approved and published to Google!");
      } else if (action === "EDIT") {
        toast.success("Custom reply saved and published to Google!");
      } else if (action === "SKIP") {
        toast.info("Review marked as skipped.");
      }
      setActive(null);
    } catch (err: any) {
      toast.error(err.message || "Failed to perform action");
    } finally {
      setActionLoading(false);
    }
  };

  const handleSendWhatsApp = () => {
    toast.success(`Approval draft sent to WhatsApp!`);
  };

  return (
    <>
      <PageHeader title="Reviews" subtitle="Inbox of every review across your locations." />

      <div className="card-soft p-3 flex items-center gap-2 overflow-x-auto mb-4">
        <Filter className="size-4 text-muted-foreground shrink-0 ml-2" />
        {filters.map((f) => (
          <button
            key={f}
            onClick={() => setFilter(f)}
            className={`shrink-0 rounded-full px-3 py-1.5 text-xs font-medium transition ${
              filter === f ? "bg-primary text-primary-foreground" : "hover:bg-secondary text-muted-foreground"
            }`}
          >
            {f}
          </button>
        ))}
      </div>

      <div className="card-soft overflow-hidden">
        <div className="hidden md:grid grid-cols-12 gap-4 px-5 py-3 bg-secondary/40 border-b border-border text-[11px] font-bold uppercase tracking-wider text-muted-foreground">
          <div className="col-span-3">Reviewer</div>
          <div className="col-span-4">Review</div>
          <div className="col-span-2">Location</div>
          <div className="col-span-1">Sentiment</div>
          <div className="col-span-1">Reply</div>
          <div className="col-span-1 text-right">Actions</div>
        </div>

        {loading ? (
          <div className="flex items-center justify-center p-12 text-muted-foreground gap-2">
            <Loader2 className="size-5 animate-spin" />
            <span>Loading reviews from database...</span>
          </div>
        ) : reviews.length === 0 ? (
          <div className="text-center p-12 text-muted-foreground">No reviews found matching "{filter}".</div>
        ) : (
          reviews.map((r) => (
            <div
              key={r.id}
              className="grid md:grid-cols-12 gap-4 px-5 py-4 border-b border-border/50 last:border-0 hover:bg-secondary/30 transition cursor-pointer items-center"
              onClick={() => handleOpenReview(r)}
            >
              <div className="md:col-span-3 flex items-center gap-3">
                <div className="size-9 rounded-full bg-bloom-soft text-bloom grid place-items-center text-xs font-semibold shrink-0">
                  {r.avatar_initials}
                </div>
                <div>
                  <div className="text-sm font-medium">{r.reviewer_name}</div>
                  <div className="text-xs text-muted-foreground">
                    {"★".repeat(r.rating)}
                    {"☆".repeat(5 - r.rating)} · {r.review_date}
                  </div>
                </div>
              </div>

              <div className="md:col-span-4 text-sm text-foreground/80 line-clamp-2">
                {r.text || <span className="italic text-muted-foreground">No text · rating only</span>}
              </div>

              <div className="md:col-span-2 text-sm text-muted-foreground truncate">
                {r.location_name || "Main Branch"}
              </div>

              <div className="md:col-span-1">
                <StatusBadge tone={r.sentiment.toLowerCase() as any}>{r.sentiment}</StatusBadge>
              </div>

              <div className="md:col-span-1">
                <StatusBadge tone={r.reply_status.toLowerCase() as any}>{r.reply_status}</StatusBadge>
              </div>

              <div className="md:col-span-1 flex md:justify-end gap-1">
                <button className="p-1.5 hover:bg-secondary rounded" title="View / Edit">
                  <Edit3 className="size-3.5" />
                </button>
              </div>
            </div>
          ))
        )}
      </div>

      {/* Review Details & Action Modal */}
      <Dialog open={!!active} onOpenChange={(o) => !o && setActive(null)}>
        <DialogContent className="max-w-2xl">
          {active && (
            <>
              <DialogHeader>
                <DialogTitle className="font-serif text-2xl">Review from {active.reviewer_name}</DialogTitle>
              </DialogHeader>

              <div className="space-y-5">
                <div className="card-soft p-4 bg-secondary/40">
                  <div className="flex justify-between text-xs text-muted-foreground mb-2">
                    <span>
                      {"★".repeat(active.rating)}
                      {"☆".repeat(5 - active.rating)} · {active.location_name}
                    </span>
                    <span>{active.review_date}</span>
                  </div>
                  <p className="text-sm">{active.text || <em>No text — rating only</em>}</p>
                </div>

                <div>
                  <div className="flex items-center gap-2 mb-2">
                    <Bot className="size-4 text-bloom" />
                    <span className="text-xs font-bold uppercase tracking-wider text-bloom">AI-generated reply</span>
                    <span className="text-xs text-muted-foreground">· Sentiment: {active.sentiment}</span>
                  </div>
                  <textarea
                    value={draftText}
                    onChange={(e) => setDraftText(e.target.value)}
                    rows={5}
                    className="w-full rounded-lg border border-input bg-background p-3 text-sm focus:outline-none focus:ring-2 focus:ring-ring leading-relaxed"
                  />
                </div>

                <div className="flex flex-wrap gap-2 pt-2">
                  <button
                    onClick={() => handleAction("YES")}
                    disabled={actionLoading}
                    className="rounded-full bg-primary text-primary-foreground px-5 py-2.5 text-sm font-medium inline-flex items-center gap-2 hover:opacity-90 disabled:opacity-50"
                  >
                    {actionLoading ? <Loader2 className="size-3.5 animate-spin" /> : <Send className="size-3.5" />}
                    Post reply to Google
                  </button>

                  <button
                    onClick={handleSendWhatsApp}
                    className="rounded-full border border-border px-5 py-2.5 text-sm font-medium inline-flex items-center gap-2 hover:bg-secondary"
                  >
                    <MessageSquare className="size-3.5" /> Send to WhatsApp
                  </button>

                  <button
                    onClick={() => handleAction("EDIT")}
                    disabled={actionLoading}
                    className="rounded-full border border-border px-5 py-2.5 text-sm font-medium inline-flex items-center gap-2 hover:bg-secondary disabled:opacity-50"
                  >
                    <CheckCircle2 className="size-3.5 text-teal" /> Save Edited Draft
                  </button>

                  <button
                    onClick={() => handleAction("SKIP")}
                    disabled={actionLoading}
                    className="rounded-full border border-border px-5 py-2.5 text-sm font-medium inline-flex items-center gap-2 hover:bg-secondary disabled:opacity-50"
                  >
                    <SkipForward className="size-3.5 text-muted-foreground" /> SKIP
                  </button>
                </div>
              </div>
            </>
          )}
        </DialogContent>
      </Dialog>
    </>
  );
}
