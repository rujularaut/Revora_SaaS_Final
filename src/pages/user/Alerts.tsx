import { useCallback, useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { PageHeader, EmptyState } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { LoadState } from "@/components/dashboard/LoadState";
import { Pager } from "@/components/dashboard/Pager";
import { CheckCircle2, MessageSquare, Pencil } from "lucide-react";
import { apiClient } from "@/lib/api";
import { ALERT_DELIVERY, deliveryNote } from "@/lib/alert-delivery";
import type { LocationSummary, ReviewPage, ReviewResponse } from "@/lib/contracts";
import { AT_GOOGLE, NEEDS_DECISION, NOT_PUBLISHED, REPLY_STAGES } from "@/lib/reply-stage";
import { draftLabel, sourceLabel } from "@/lib/reviews";
import { messageOf, useLoad } from "@/hooks/use-load";
import { toast } from "sonner";

const PAGE_SIZE = 10;
const FILTERS = ["undecided", "location_id", "source"];
const selectClass =
  "min-w-0 text-xs rounded-full border border-input bg-background px-3 py-1.5 focus:outline-none focus:ring-1 focus:ring-primary";

export default function Alerts() {
  // As in the inbox, the filters live in the URL.
  const [searchParams, setSearchParams] = useSearchParams();
  const query = new URLSearchParams();
  for (const name of [...FILTERS, "sort"]) {
    const value = searchParams.get(name);
    if (value) query.set(name, value);
  }
  const page = Math.max(1, Number.parseInt(searchParams.get("page") ?? "", 10) || 1);
  if (page > 1) query.set("page", String(page));
  query.set("page_size", String(PAGE_SIZE));
  const load = useLoad<ReviewPage>(`/reviews/alerts/negative?${query}`);
  const locations = useLoad<LocationSummary[]>("/locations");
  const filtered = FILTERS.some((name) => searchParams.get(name));
  const [busyId, setBusyId] = useState<number | null>(null);

  const setParam = useCallback(
    (name: string, value: string, replace = false) =>
      setSearchParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          if (value) next.set(name, value);
          else next.delete(name);
          if (name !== "page") next.delete("page");
          return next;
        },
        { replace }
      ),
    [setSearchParams]
  );
  const setPage = (number: number) => setParam("page", number > 1 ? String(number) : "");

  // The page no longer exists, for example after its last alert was decided.
  const beyondTheEnd = page > 1 && load.data?.items.length === 0;
  useEffect(() => {
    if (beyondTheEnd) setParam("page", "", true);
  }, [beyondTheEnd, setParam]);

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

  const filter = (name: string, label: string, options: [string, string][]) => (
    <select aria-label={label} value={searchParams.get(name) ?? ""} onChange={(e) => setParam(name, e.target.value)} className={selectClass}>
      {options.map(([value, text]) => (
        <option key={value} value={value}>
          {text}
        </option>
      ))}
    </select>
  );

  return (
    <>
      <PageHeader title="Negative Alerts" subtitle="Reviews with 1 or 2 stars, and manual reviews that sound negative." />

      <div className="card-soft p-4 mb-4 flex items-start gap-3 text-sm text-muted-foreground">
        <MessageSquare className="size-4 shrink-0 mt-0.5" />
        <p>
          If you turned WhatsApp alerts on, a negative review that you add sends one message. Reviews imported from Google are only
          listed here.{" "}
          <Link to="/app/whatsapp" className="underline">
            WhatsApp settings
          </Link>
        </p>
      </div>

      <div className="card-soft p-4 mb-4 grid grid-cols-2 md:flex gap-2">
        {filter("undecided", "Decision", [["", "Decided or not"], ["true", "Not decided yet"], ["false", "Decided"]])}
        {filter("location_id", "Location", [
          ["", locations.error ? "Locations could not be loaded" : "All locations"],
          ...(locations.data ?? []).map((l): [string, string] => [String(l.id), l.name]),
        ])}
        {filter("source", "Source", [["", "Any source"], ["manual", "Added manually"], ["google", "Google"]])}
        {filter("sort", "Order", [["", "Newest first"], ["oldest", "Oldest first"], ["rating", "Worst rating first"]])}
      </div>

      <LoadState load={load} loading="Loading alerts...">
        {(data) =>
          data.items.length === 0 ? (
            filtered ? (
              <div className="card-soft text-center py-16 px-4 text-muted-foreground text-sm">
                <p>No alerts match your current filters.</p>
                <button onClick={() => setSearchParams({})} className="mt-3 underline hover:text-foreground">
                  Clear all filters
                </button>
              </div>
            ) : (
              <EmptyState icon={CheckCircle2} title="No alerts" message="There are no negative reviews in your inbox." />
            )
          ) : (
            <div className="space-y-3">
              {data.items.map((n) => {
                const stage = REPLY_STAGES[n.reply_stage];
                const approved = n.reply_stage === "APPROVED" || n.reply_stage === "EDITED";
                return (
                  <div key={n.id} data-testid="alert" className="card-soft p-5">
                    <div className="flex flex-wrap justify-between items-start gap-2 mb-3">
                      <div className="min-w-0">
                        <h3 className="font-medium break-words">{n.reviewer_name}</h3>
                        <span className="text-xs text-muted-foreground">
                          {"★".repeat(n.rating)} · {n.location_name || "—"} · {n.review_date} ·{" "}
                          {sourceLabel(n)}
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

                    <p className="text-sm text-foreground/80 break-words">
                      {n.text || <em className="text-muted-foreground">No written comment.</em>}
                    </p>

                    {(n.final_reply_text || n.ai_draft) && (
                      <div className="mt-3 rounded-lg border border-bloom/20 bg-bloom/5 p-3">
                        <div className="text-[10px] font-bold uppercase tracking-wider text-bloom mb-1">
                          {approved ? "Approved reply" : draftLabel(n)}
                        </div>
                        <p className="text-sm break-words">{n.final_reply_text || n.ai_draft}</p>
                      </div>
                    )}
                    {approved && <p className="mt-2 text-xs text-muted-foreground">{stage.note}</p>}
                    {n.whatsapp_alert && (
                      <p className="mt-2 text-xs text-muted-foreground">
                        <span className="font-medium">{ALERT_DELIVERY[n.whatsapp_alert.status].label}.</span> {deliveryNote(n.whatsapp_alert)}
                      </p>
                    )}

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
              <Pager data={data} noun="alerts" onPage={setPage} className="card-soft" />
            </div>
          )
        }
      </LoadState>
    </>
  );
}
