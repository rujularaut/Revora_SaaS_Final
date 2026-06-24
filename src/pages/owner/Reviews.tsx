import { useState } from "react";
import { PageHeader } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { mockReviews, Review } from "@/lib/mock-data";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Bot, Send, MessageSquare, X, Edit3, CheckCircle2, SkipForward, Filter } from "lucide-react";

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
          <button key={f} onClick={() => setFilter(f)} className={`shrink-0 rounded-full px-3 py-1.5 text-xs font-medium transition ${filter === f ? "bg-primary text-primary-foreground" : "hover:bg-secondary text-muted-foreground"}`}>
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
        {mockReviews.map(r => (
          <div key={r.id} className="grid md:grid-cols-12 gap-4 px-5 py-4 border-b border-border/50 last:border-0 hover:bg-secondary/30 transition cursor-pointer items-center" onClick={() => setActive(r)}>
            <div className="md:col-span-3 flex items-center gap-3">
              <div className="size-9 rounded-full bg-bloom-soft text-bloom grid place-items-center text-xs font-semibold">{r.avatar}</div>
              <div>
                <div className="text-sm font-medium">{r.reviewer}</div>
                <div className="text-xs text-muted-foreground">{"★".repeat(r.rating)}{"☆".repeat(5 - r.rating)} · {r.date}</div>
              </div>
            </div>
            <div className="md:col-span-4 text-sm text-foreground/80 line-clamp-2">{r.text || <span className="italic text-muted-foreground">No text · rating only</span>}</div>
            <div className="md:col-span-2 text-sm text-muted-foreground">{r.location}</div>
            <div className="md:col-span-1"><StatusBadge tone={r.sentiment.toLowerCase() as any}>{r.sentiment}</StatusBadge></div>
            <div className="md:col-span-1"><StatusBadge tone={r.replyStatus.toLowerCase() as any}>{r.replyStatus}</StatusBadge></div>
            <div className="md:col-span-1 flex md:justify-end gap-1">
              <button className="p-1.5 hover:bg-secondary rounded" title="View"><Edit3 className="size-3.5" /></button>
            </div>
          </div>
        ))}
      </div>

      <Dialog open={!!active} onOpenChange={(o) => !o && setActive(null)}>
        <DialogContent className="max-w-2xl">
          {active && (
            <>
              <DialogHeader>
                <DialogTitle className="font-serif text-2xl">Review from {active.reviewer}</DialogTitle>
              </DialogHeader>
              <div className="space-y-5">
                <div className="card-soft p-4 bg-secondary/40">
                  <div className="flex justify-between text-xs text-muted-foreground mb-2">
                    <span>{"★".repeat(active.rating)}{"☆".repeat(5 - active.rating)} · {active.location}</span>
                    <span>{active.date}</span>
                  </div>
                  <p className="text-sm">{active.text || <em>No text — rating only</em>}</p>
                </div>
                <div>
                  <div className="flex items-center gap-2 mb-2">
                    <Bot className="size-4 text-bloom" />
                    <span className="text-xs font-bold uppercase tracking-wider text-bloom">AI-generated reply</span>
                    <span className="text-xs text-muted-foreground">· tone: warm · template: Five-star Thanks</span>
                  </div>
                  <textarea defaultValue={active.aiDraft} rows={5} className="w-full rounded-lg border border-input bg-background p-3 text-sm focus:outline-none focus:ring-2 focus:ring-ring" />
                </div>
                <div className="flex flex-wrap gap-2">
                  <button className="rounded-full bg-primary text-primary-foreground px-5 py-2.5 text-sm font-medium inline-flex items-center gap-2"><Send className="size-3.5" /> Post reply to Google</button>
                  <button className="rounded-full border border-border px-5 py-2.5 text-sm font-medium inline-flex items-center gap-2"><MessageSquare className="size-3.5" /> Send to WhatsApp</button>
                  <button className="rounded-full border border-border px-5 py-2.5 text-sm font-medium inline-flex items-center gap-2"><CheckCircle2 className="size-3.5" /> YES</button>
                  <button className="rounded-full border border-border px-5 py-2.5 text-sm font-medium inline-flex items-center gap-2"><SkipForward className="size-3.5" /> SKIP</button>
                </div>
              </div>
            </>
          )}
        </DialogContent>
      </Dialog>
    </>
  );
}
