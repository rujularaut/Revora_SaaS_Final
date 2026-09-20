import { PageHeader, StatCard, EmptyState } from "@/components/dashboard/StatCard";
import { mockReviews } from "@/lib/mock-data";
import { AlertTriangle, Clock, Send, ShieldCheck } from "lucide-react";

export default function Alerts() {
  const negatives = mockReviews.filter(r => r.sentiment === "Negative");

  return (
    <>
      <PageHeader title="Negative Alerts" subtitle="Urgent reputation events that need your attention." />
      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        <StatCard label="All negative" value={negatives.length} icon={AlertTriangle} />
        <StatCard label="Unresolved" value={0} />
        <StatCard label="Avg response" value="—" icon={Clock} />
        <StatCard label="Urgent sent" value="0" icon={Send} />
      </div>

      {negatives.length === 0 ? (
        <EmptyState
          icon={ShieldCheck}
          title="No negative alerts"
          message="Everything looks great! Negative reviews triggering WhatsApp alerts will show up here."
        />
      ) : null}
    </>
  );
}
