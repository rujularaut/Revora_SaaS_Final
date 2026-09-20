import { useState } from "react";
import { PageHeader, EmptyState } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { mockReviews, Review } from "@/lib/mock-data";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Bot, Send, MessageSquare, X, Edit3, CheckCircle2, SkipForward, Filter, Star } from "lucide-react";

const filters = ["All", "New", "Negative", "Positive", "Pending Approval", "Replied", "Skipped", "Failed"];

export default function Reviews() {
  const [active, setActive] = useState<Review | null>(null);
  const [filter, setFilter] = useState("All");

  return (
    <>
      <PageHeader title="Reviews" subtitle="Inbox of every review across your locations." />

      <div className="card-soft p-3 flex items-center gap-2 overflow-x-auto mb-4">
        <Filter className="size-4 text-muted-foreground shrink-0 ml-2" />
        {filters.map(f => (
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

      {mockReviews.length === 0 ? (
        <EmptyState
          icon={Star}
          title="No reviews found"
          message="Incoming Google reviews will populate here automatically once connected."
        />
      ) : (
        <div className="card-soft overflow-hidden">
          <div className="hidden md:grid grid-cols-12 gap-4 px-5 py-3 bg-secondary/40 border-b border-border text-[11px] font-bold uppercase tracking-wider text-muted-foreground">
            <div className="col-span-3">Reviewer</div>
            <div className="col-span-4">Review</div>
            <div className="col-span-2">Location</div>
            <div className="col-span-1">Sentiment</div>
            <div className="col-span-1">Reply</div>
            <div className="col-span-1 text-right">Actions</div>
          </div>
          {mockReviews.map(r => (
            <div
              key={r.id}
              className="grid md:grid-cols-12 gap-4 px-5 py-4 border-b border-border/50 last:border-0 hover:bg-secondary/30 transition cursor-pointer items-center"
              onClick={() => setActive(r)}
            >
              <div className="md:col-span-3 flex items-center gap-3">
                <div className="size-9 rounded-full bg-bloom-soft text-bloom grid place-items-center text-xs font-semibold">
                  {r.avatar}
                </div>
                <div>
                  <div className="text-sm font-medium">{r.reviewer}</div>
                  <div className="text-xs text-muted-foreground">
                    {"★".repeat(r.rating)}{"☆".repeat(5 - r.rating)} · {r.date}
                  </div>
                </div>
              </div>
              <div className="md:col-span-4 text-sm text-foreground/80 line-clamp-2">
                {r.text || <span className="italic text-muted-foreground">No text · rating only</span>}
              </div>
              <div className="md:col-span-2 text-sm text-muted-foreground">{r.location}</div>
              <div className="md:col-span-1">
                <StatusBadge tone={r.sentiment.toLowerCase() as any}>{r.sentiment}</StatusBadge>
              </div>
              <div className="md:col-span-1">
                <StatusBadge tone={r.replyStatus.toLowerCase() as any}>{r.replyStatus}</StatusBadge>
              </div>
              <div className="md:col-span-1 flex md:justify-end gap-1">
                <button className="p-1.5 hover:bg-secondary rounded" title="View">
                  <Edit3 className="size-3.5" />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      <Dialog open={!!active} onOpenChange={(o) => !o && setActive(null)}>
        <DialogContent className="max-w-2xl">
          {active && (
            <>
              <DialogHeader>
                <DialogTitle>Review Details</DialogTitle>
              </DialogHeader>
              <div className="space-y-4">
                <p className="text-sm">{active.text}</p>
              </div>
            </>
          )}
        </DialogContent>
      </Dialog>
    </>
  );
}
