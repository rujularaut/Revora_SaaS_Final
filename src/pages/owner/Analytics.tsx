import { PageHeader, StatCard, EmptyState } from "@/components/dashboard/StatCard";
import { BarChart3, Bot } from "lucide-react";

export default function Analytics() {
  return (
    <>
      <PageHeader title="Analytics" subtitle="Weekly and monthly view of your reputation performance." />
      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        <StatCard label="Reviews received" value="0" />
        <StatCard label="Replies posted" value="0" />
        <StatCard label="Avg rating" value="0.0" />
        <StatCard label="Avg response time" value="—" />
      </div>

      <div className="grid lg:grid-cols-2 gap-4 mb-6">
        <div className="card-soft p-6">
          <h3 className="font-serif text-xl mb-4">Reply velocity</h3>
          <EmptyState
            icon={BarChart3}
            title="No reply trend data"
            message="Reply time and volume graphs will plot here as reviews are answered."
          />
        </div>

        <div className="card-soft p-6">
          <h3 className="font-serif text-xl mb-4">Tone usage</h3>
          <EmptyState
            icon={Bot}
            title="No AI responses yet"
            message="AI response tone distribution will appear after your first reply is drafted."
          />
        </div>
      </div>
    </>
  );
}
