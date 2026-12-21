import { useState } from "react";
import { PageHeader, StatCard } from "@/components/dashboard/StatCard";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { LoadError } from "@/components/dashboard/LoadState";
import { useLoad } from "@/hooks/use-load";
import { Loader2, Download, Calendar, Filter } from "lucide-react";
import { formatMetric, TOTALS_UNAVAILABLE, UNAVAILABLE, type Metric } from "@/lib/metrics";
import { toast } from "sonner";

interface AnalyticsOverview {
  review_totals_available: boolean;
  total_reviews: Metric;
  average_rating: Metric;
  replies_posted: number;
  reviews_trend: Array<{ week: string; reviews: Metric; replies: number }>;
  locations_performance: Array<{
    id: string;
    name: string;
    city: string;
    totalReviews: Metric;
    rating: Metric;
    pendingReplies: Metric;
    negativeReviews: Metric;
    status: string;
  }>;
}

const timePeriods = [
  { label: "7 Days", value: 7 },
  { label: "30 Days", value: 30 },
  { label: "90 Days", value: 90 },
  { label: "All Time", value: 0 },
];

export default function Analytics() {
  const [selectedDays, setSelectedDays] = useState<number>(30);
  const { data, error, loading, reload } = useLoad<AnalyticsOverview>(`/analytics/overview${selectedDays > 0 ? `?days=${selectedDays}` : ""}`);

  const totalsAvailable = data?.review_totals_available ?? false;
  const trend = data?.reviews_trend || [];
  const locations = data?.locations_performance || [];

  const handleExportCSV = () => {
    if (!data) return;

    let csvContent = "data:text/csv;charset=utf-8,";
    csvContent += "Location,City,Total Reviews,Avg Rating,Pending Replies,Negative Reviews\n";

    locations.forEach((loc) => {
      const metrics = [loc.totalReviews, loc.rating, loc.pendingReplies, loc.negativeReviews];
      csvContent += `"${loc.name}","${loc.city}",${metrics.map((m) => m ?? UNAVAILABLE).join(",")}\n`;
    });

    const encodedUri = encodeURI(csvContent);
    const link = document.createElement("a");
    link.setAttribute("href", encodedUri);
    link.setAttribute("download", `tickreply_reputation_analytics_${selectedDays || "all"}days.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    toast.success("Analytics CSV exported successfully!");
  };

  return (
    <>
      <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4 mb-6">
        <PageHeader
          title="Performance & Reputation Analytics"
          subtitle="Your reviews, published replies and locations."
        />

        <div className="flex items-center gap-2 self-start md:self-auto">
          {/* Time range selector */}
          <div className="bg-muted p-1 rounded-full flex items-center border border-border">
            {timePeriods.map((p) => (
              <button
                key={p.value}
                onClick={() => setSelectedDays(p.value)}
                className={`px-3 py-1 rounded-full text-xs font-medium transition ${
                  selectedDays === p.value
                    ? "bg-card text-foreground shadow-xs font-semibold"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                {p.label}
              </button>
            ))}
          </div>

          <button
            onClick={handleExportCSV}
            disabled={!data}
            className="rounded-full border border-border px-3.5 py-1.5 text-xs font-medium inline-flex items-center gap-1.5 hover:bg-muted transition shadow-xs disabled:opacity-50"
          >
            <Download className="size-3.5" /> Export CSV
          </button>
        </div>
      </div>

      {loading ? (
        <div className="flex items-center justify-center p-16 text-muted-foreground">
          <Loader2 className="size-6 animate-spin mr-2" /> Computing analytics metrics...
        </div>
      ) : !data ? (
        <LoadError message={error ?? "Something went wrong."} onRetry={reload} />
      ) : (
        <>
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
            <StatCard label="Reviews Received" value={formatMetric(data?.total_reviews)} hint={totalsAvailable ? undefined : UNAVAILABLE} />
            <StatCard label="Replies Posted" value={formatMetric(data?.replies_posted)} hint="published on Google by TickReply" />
            <StatCard label="Average Rating" value={formatMetric(data?.average_rating, 2)} hint={totalsAvailable ? undefined : UNAVAILABLE} />
            <StatCard label="Avg Response Time" value="—" hint={UNAVAILABLE} />
          </div>
          {data && !totalsAvailable && <p className="text-xs text-muted-foreground mb-6">{TOTALS_UNAVAILABLE}</p>}

          <div className="grid lg:grid-cols-3 gap-6 mb-6">
            <div className="card-soft p-6 lg:col-span-2 border border-border/80">
              <div className="flex items-center justify-between mb-4">
                <h3 className="font-serif text-xl font-semibold">Replies Posted per Week</h3>
                <span className="text-xs text-muted-foreground">Last 6 weeks</span>
              </div>
              <ResponsiveContainer width="100%" height={260}>
                <AreaChart data={trend}>
                  <defs>
                    <linearGradient id="velocity" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="hsl(var(--primary))" stopOpacity={0.3} />
                      <stop offset="100%" stopColor="hsl(var(--primary))" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid stroke="hsl(var(--border))" strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="week" stroke="hsl(var(--muted-foreground))" fontSize={12} />
                  <YAxis allowDecimals={false} stroke="hsl(var(--muted-foreground))" fontSize={12} />
                  <Tooltip contentStyle={{ background: "hsl(var(--card))", border: "1px solid hsl(var(--border))", borderRadius: 12 }} />
                  <Area type="monotone" dataKey="replies" name="Replies posted" stroke="hsl(var(--primary))" fill="url(#velocity)" strokeWidth={2} />
                </AreaChart>
              </ResponsiveContainer>
            </div>

            <div className="card-soft p-6 border border-border/80">
              <h3 className="font-serif text-xl font-semibold mb-2">AI Tone Usage</h3>
              <p className="text-sm text-muted-foreground">
                {UNAVAILABLE}. TickReply does not record which tone each reply was sent with.
              </p>
            </div>
          </div>

          <div className="card-soft p-6 border border-border/80">
            <h3 className="font-serif text-xl font-semibold mb-4">Location Performance Breakdown</h3>
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="uppercase tracking-wider text-muted-foreground border-b border-border text-[10px] font-bold">
                  <tr>
                    <th className="py-2.5">Location Outlet</th>
                    <th className="py-2.5 text-right">Reviews</th>
                    <th className="py-2.5 text-right">Average Rating</th>
                    <th className="py-2.5 text-right">Pending Replies</th>
                    <th className="py-2.5 text-right">Negative Reviews</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/50">
                  {locations.length === 0 ? (
                    <tr>
                      <td colSpan={5} className="py-8 text-center text-muted-foreground">
                        No location metrics recorded yet.
                      </td>
                    </tr>
                  ) : (
                    locations.map((l) => (
                      <tr key={l.id} className="hover:bg-muted/30 transition">
                        <td className="py-3 font-medium text-foreground">{l.name}</td>
                        <td className="py-3 text-right font-mono">{formatMetric(l.totalReviews)}</td>
                        <td className="py-3 text-right font-semibold text-foreground">{l.rating == null ? "—" : `${l.rating.toFixed(1)}★`}</td>
                        <td className="py-3 text-right font-mono text-muted-foreground">{formatMetric(l.pendingReplies)}</td>
                        <td className="py-3 text-right font-mono font-semibold text-destructive">{formatMetric(l.negativeReviews)}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </>
  );
}
