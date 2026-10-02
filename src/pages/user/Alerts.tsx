import { useState, useEffect } from "react";
import { PageHeader, StatCard } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { AlertTriangle, Clock, Send, CheckCircle2, Loader2 } from "lucide-react";
import { apiClient } from "@/lib/api";
import { toast } from "sonner";
import { ReviewItem, ACTION_STATUS_LABEL } from "@/pages/user/Reviews";

export default function Alerts() {
  const [negatives, setNegatives] = useState<ReviewItem[]>([]);
  const [loading, setLoading] = useState(true);

  const fetchAlerts = async () => {
    try {
      setLoading(true);
      const data = await apiClient<ReviewItem[]>("/reviews/alerts/negative");
      setNegatives(data);
    } catch (err: any) {
      toast.error(err.message || "Failed to load alerts");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchAlerts();
  }, []);

  const handleResolve = async (id: number) => {
    try {
      await apiClient(`/reviews/${id}/action`, {
        method: "PUT",
        data: { action: "YES" },
      });
      toast.success("Reply approved and saved. Google posting is not connected yet.");
      setNegatives((prev) => prev.filter((n) => n.id !== id));
    } catch (err: any) {
      toast.error(err.message || "Failed to resolve alert");
    }
  };

  const handleSendReminder = (reviewer: string) => {
    toast.success(`Follow-up reminder sent to WhatsApp regarding review from ${reviewer}!`);
  };

  return (
    <>
      <PageHeader title="Negative Alerts" subtitle="Urgent reputation events that need your attention." />

      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        <StatCard label="All negative" value={negatives.length.toString()} icon={AlertTriangle} />
        <StatCard label="Unresolved" value={negatives.filter((n) => n.user_action === "Pending").length.toString()} hint="action needed" />
        <StatCard label="Avg response" value="18m" hint="last 30 days" icon={Clock} />
        <StatCard label="Urgent alerts" value={negatives.length.toString()} hint="this month" icon={Send} />
      </div>

      <div className="card-soft p-5 mb-6 bg-destructive/5 border-destructive/30">
        <div className="flex items-start gap-3">
          <AlertTriangle className="size-5 text-destructive shrink-0 mt-0.5" />
          <div className="flex-1">
            <div className="text-xs font-bold uppercase tracking-wider text-destructive">
              Urgent WhatsApp Alert preview
            </div>
            <pre className="mt-3 text-sm whitespace-pre-wrap font-sans text-foreground/80 leading-relaxed">
{`🚨 New negative review for your branch

Rating: 1 star
Review: "Very bad service, had to wait 1 hour."

AI Draft: Hi Anita, we're truly sorry for your experience…

Reply? YES | EDIT | SKIP`}
            </pre>
          </div>
        </div>
      </div>

      {loading ? (
        <div className="flex items-center justify-center p-12 text-muted-foreground gap-2">
          <Loader2 className="size-5 animate-spin" />
          <span>Loading negative alerts...</span>
        </div>
      ) : negatives.length === 0 ? (
        <div className="card-soft p-8 text-center text-muted-foreground">
          <CheckCircle2 className="size-8 text-teal mx-auto mb-2" />
          <h3 className="font-semibold text-foreground">No urgent negative reviews</h3>
          <p className="text-sm mt-1">All negative reviews have been addressed and resolved.</p>
        </div>
      ) : (
        <div className="space-y-3">
          {negatives.map((n) => (
            <div key={n.id} className="card-soft p-5">
              <div className="flex justify-between items-start mb-3">
                <div>
                  <div className="flex items-center gap-2">
                    <h3 className="font-medium">{n.reviewer_name}</h3>
                    <span className="text-xs text-muted-foreground">
                      {"★".repeat(n.rating)} · {n.location_name || "Main Branch"} · {n.review_date}
                    </span>
                  </div>
                </div>
                <div className="flex gap-2">
                  <StatusBadge tone="negative">Negative</StatusBadge>
                  <StatusBadge tone="pending">{ACTION_STATUS_LABEL[n.action_status ?? "WAITING"]}</StatusBadge>
                  {n.whatsapp_action && (
                    <StatusBadge tone="pending">via WhatsApp: {n.whatsapp_action}</StatusBadge>
                  )}
                </div>
              </div>

              <p className="text-sm text-foreground/80">{n.text}</p>

              {n.ai_draft && (
                <div className="mt-3 rounded-lg border border-bloom/20 bg-bloom/5 p-3">
                  <div className="text-[10px] font-bold uppercase tracking-wider text-bloom mb-1">
                    AI suggested apology
                  </div>
                  <p className="text-sm">{n.ai_draft}</p>
                </div>
              )}

              <div className="mt-3 flex flex-wrap gap-2">
                <button
                  onClick={() => handleResolve(n.id)}
                  className="rounded-full bg-primary text-primary-foreground px-4 py-2 text-xs font-medium inline-flex items-center gap-1.5 hover:opacity-90 transition"
                >
                  <CheckCircle2 className="size-3.5" /> Resolve & Post Apology
                </button>
                <button
                  onClick={() => handleSendReminder(n.reviewer_name)}
                  className="rounded-full border border-border px-4 py-2 text-xs font-medium inline-flex items-center gap-1.5 hover:bg-secondary transition"
                >
                  <Send className="size-3.5" /> Send WhatsApp reminder
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </>
  );
}
