import { useState } from "react";
import { Link } from "react-router-dom";
import { PageHeader, StatCard, EmptyState } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { LoadState } from "@/components/dashboard/LoadState";
import { AlertTriangle, Clock, CheckCircle2, MessageSquare, Pencil } from "lucide-react";
import { apiClient } from "@/lib/api";
import type { ReviewResponse } from "@/lib/contracts";
import { UNAVAILABLE } from "@/lib/metrics";
import { AT_GOOGLE, NEEDS_DECISION, NOT_PUBLISHED, REPLY_STAGES } from "@/lib/reply-stage";
import { messageOf, useLoad } from "@/hooks/use-load";
import { toast } from "sonner";

export default function Alerts() {
  const load = useLoad<ReviewResponse[]>("/reviews/alerts/negative");
  const [busyId, setBusyId] = useState<number | null>(null);

  const approve = async (review: ReviewResponse) => {
    setBusyId(review.id);
    try {
      await apiClient(`/reviews/${review.id}/action`, { method: "PUT", data: { action: "YES" } });
      toast.success("Reply approved and saved in TickReply.", { description: review.from_google ? NOT_PUBLISHED : undefined });
      load.reload();
    } catch (err) {
      toast.error(messageOf(err));
    } finally {
      setBusyId(null);
    }
  };

  // Counts of Google reviews are not available; see backend/app/core/review_metrics.py.
  const countable = load.data !== null && !load.data.some((n) => n.from_google);
  const hint = countable ? undefined : UNAVAILABLE;
  const waiting = (load.data ?? []).filter((n) => NEEDS_DECISION.includes(n.reply_stage)).length;

  return (
    <>
      <PageHeader title="Negative Alerts" subtitle="Reviews with 1 or 2 stars, and manual reviews that sound negative." />

      <div className="grid sm:grid-cols-3 gap-4 mb-6">
        <StatCard label="All alerts" value={countable ? load.data.length : "—"} hint={hint} icon={AlertTriangle} />
        <StatCard label="Not decided yet" value={countable ? waiting : "—"} hint={hint} />
        <StatCard label="Avg response" value="—" hint={UNAVAILABLE} icon={Clock} />
      </div>

      <div className="card-soft p-4 mb-6 flex items-start gap-3 text-sm text-muted-foreground">
        <MessageSquare className="size-4 shrink-0 mt-0.5" />
        <p>
          WhatsApp alerts cover negative reviews that are added manually. Reviews imported from Google are only listed here,
          and reminders cannot be sent yet.{" "}
          <Link to="/app/whatsapp" className="underline">
            WhatsApp settings
          </Link>
        </p>
      </div>

      <LoadState load={load} loading="Loading alerts...">
        {(alerts) =>
          alerts.length === 0 ? (
            <EmptyState icon={CheckCircle2} title="No alerts" message="There are no negative reviews in your inbox." />
          ) : (
            <div className="space-y-3">
              {alerts.map((n) => {
                const stage = REPLY_STAGES[n.reply_stage];
                const approved = n.reply_stage === "APPROVED" || n.reply_stage === "EDITED";
                return (
                  <div key={n.id} data-testid="alert" className="card-soft p-5">
                    <div className="flex flex-wrap justify-between items-start gap-2 mb-3">
                      <div>
                        <h3 className="font-medium">{n.reviewer_name}</h3>
                        <span className="text-xs text-muted-foreground">
                          {"★".repeat(n.rating)} · {n.location_name || "—"} · {n.review_date} ·{" "}
                          {n.from_google ? "Google" : "Added manually"}
                        </span>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {n.sentiment && (
                          <StatusBadge tone={n.sentiment === "Negative" ? "negative" : "neutral"}>{n.sentiment}</StatusBadge>
                        )}
                        <StatusBadge tone={stage.tone}>{stage.label}</StatusBadge>
                        {n.whatsapp_action && <StatusBadge tone="neutral">Answered on WhatsApp</StatusBadge>}
                      </div>
                    </div>

                    <p className="text-sm text-foreground/80">
                      {n.text || <em className="text-muted-foreground">No written comment.</em>}
                    </p>

                    {(n.final_reply_text || n.ai_draft) && (
                      <div className="mt-3 rounded-lg border border-bloom/20 bg-bloom/5 p-3">
                        <div className="text-[10px] font-bold uppercase tracking-wider text-bloom mb-1">
                          {approved ? "Approved reply" : "Suggested reply"}
                        </div>
                        <p className="text-sm">{n.final_reply_text || n.ai_draft}</p>
                      </div>
                    )}
                    {approved && <p className="mt-2 text-xs text-muted-foreground">{stage.note}</p>}

                    <div className="mt-3 flex flex-wrap gap-2">
                      {NEEDS_DECISION.includes(n.reply_stage) && n.ai_draft && (
                        <button
                          onClick={() => approve(n)}
                          disabled={busyId !== null}
                          className="rounded-full bg-primary text-primary-foreground px-4 py-2 text-xs font-medium inline-flex items-center gap-1.5 hover:opacity-90 transition disabled:opacity-50"
                        >
                          <CheckCircle2 className="size-3.5" /> Approve reply
                        </button>
                      )}
                      <Link
                        to={`/app/reviews?review=${n.id}`}
                        className="rounded-full border border-border px-4 py-2 text-xs font-medium inline-flex items-center gap-1.5 hover:bg-secondary transition"
                      >
                        <Pencil className="size-3.5" />{" "}
                        {AT_GOOGLE.includes(n.reply_stage) ? "Open review" : n.ai_draft ? "Edit reply" : "Write a reply"}
                      </Link>
                    </div>
                  </div>
                );
              })}
            </div>
          )
        }
      </LoadState>
    </>
  );
}
