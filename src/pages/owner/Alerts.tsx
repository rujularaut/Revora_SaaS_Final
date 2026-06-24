import { PageHeader, StatCard } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { mockReviews } from "@/lib/mock-data";
import { AlertTriangle, Clock, Send, CheckCircle2 } from "lucide-react";

export default function Alerts() {
  const negatives = mockReviews.filter(r => r.sentiment === "Negative");
  return (
    <>
      <PageHeader title="Negative Alerts" subtitle="Urgent reputation events that need your attention." />
      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        <StatCard label="All negative" value="7" icon={AlertTriangle} />
        <StatCard label="Unresolved" value="3" hint="action needed" />
        <StatCard label="Avg response" value="42m" hint="last 30 days" icon={Clock} />
        <StatCard label="Urgent sent" value="12" hint="this month" icon={Send} />
      </div>

      <div className="card-soft p-5 mb-6 bg-destructive/5 border-destructive/30">
        <div className="flex items-start gap-3">
          <AlertTriangle className="size-5 text-destructive shrink-0 mt-0.5" />
          <div className="flex-1">
            <div className="text-xs font-bold uppercase tracking-wider text-destructive">Urgent WhatsApp Alert preview</div>
            <pre className="mt-3 text-sm whitespace-pre-wrap font-sans text-foreground/80 leading-relaxed">
{`🚨 New negative review for Glow Salon — Pune Branch

Rating: 1 star
Review: "Very bad service, had to wait 1 hour."

AI Draft: Hi Anita, we're truly sorry for your experience…

Reply? YES | EDIT | SKIP`}
            </pre>
          </div>
        </div>
      </div>

      <div className="space-y-3">
        {negatives.map(n => (
          <div key={n.id} className="card-soft p-5">
            <div className="flex justify-between items-start mb-3">
              <div>
                <div className="flex items-center gap-2">
                  <h3 className="font-medium">{n.reviewer}</h3>
                  <span className="text-xs text-muted-foreground">{"★".repeat(n.rating)} · {n.location} · {n.date}</span>
                </div>
              </div>
              <div className="flex gap-2">
                <StatusBadge tone="negative">Negative</StatusBadge>
                <StatusBadge tone="pending">Awaiting reply</StatusBadge>
              </div>
            </div>
            <p className="text-sm text-foreground/80">{n.text}</p>
            <div className="mt-3 rounded-lg border border-bloom/20 bg-bloom/5 p-3">
              <div className="text-[10px] font-bold uppercase tracking-wider text-bloom mb-1">AI suggested apology</div>
              <p className="text-sm">{n.aiDraft}</p>
            </div>
            <div className="mt-3 flex flex-wrap gap-2">
              <button className="rounded-full bg-primary text-primary-foreground px-4 py-2 text-xs font-medium inline-flex items-center gap-1.5"><CheckCircle2 className="size-3.5" /> Resolve</button>
              <button className="rounded-full border border-border px-4 py-2 text-xs font-medium inline-flex items-center gap-1.5"><Send className="size-3.5" /> Send reminder</button>
            </div>
          </div>
        ))}
      </div>
    </>
  );
}
