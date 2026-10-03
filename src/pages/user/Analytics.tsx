import { useEffect, useState } from "react";
import { PageHeader, StatCard } from "@/components/dashboard/StatCard";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis, PieChart, Pie, Cell } from "recharts";
import { apiClient } from "@/lib/api";
import { Loader2, Download, Calendar, Filter } from "lucide-react";
import { toast } from "sonner";

const COLORS = ["hsl(var(--primary))", "hsl(160 84% 39%)", "hsl(38 92% 50%)", "hsl(217 91% 60%)"];

interface AnalyticsOverview {
  total_reviews: number;
  average_rating: number;
  pending_replies: number;
  negative_reviews: number;
  replies_posted: number;
  auto_replies: number;
  avg_response_time?: string;
  reviews_trend: Array<{ week: string; reviews: number; replies: number }>;
  tone_usage: Array<{ name: string; value: number }>;
  locations_performance: Array<{
    id: string;
    name: string;
    city: string;
    totalReviews: number;
    rating: number;
    pendingReplies: number;
    negativeReviews: number;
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
  const [data, setData] = useState<AnalyticsOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [selectedDays, setSelectedDays] = useState<number>(30);

  const loadAnalytics = async (days = selectedDays) => {
    try {
      setLoading(true);
      const query = days > 0 ? `?days=${days}` : "";
      const res = await apiClient<AnalyticsOverview>(`/analytics/overview${query}`);
      setData(res);
    } catch (err) {
      console.error("Failed to load analytics:", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAnalytics(selectedDays);
  }, [selectedDays]);

  const totalReviews = data?.total_reviews ?? 0;
  const repliesPosted = data?.replies_posted ?? 0;
  const avgRating = data?.average_rating ? data.average_rating.toFixed(2) : "5.0";
  const avgResponseTime = data?.avg_response_time || "18m";
  const trend = data?.reviews_trend || [];
  const tones = data?.tone_usage || [
    { name: "Warm", value: 0 },
    { name: "Professional", value: 0 },
    { name: "Apologetic", value: 0 },
    { name: "Friendly", value: 0 },
  ];
  const locations = data?.locations_performance || [];

  const handleExportCSV = () => {
    if (!data) return;

    let csvContent = "data:text/csv;charset=utf-8,";
    csvContent += "Location,City,Total Reviews,Avg Rating,Pending Replies,Negative Reviews\n";

    locations.forEach((loc) => {
      csvContent += `"${loc.name}","${loc.city}",${loc.totalReviews},${loc.rating},${loc.pendingReplies},${loc.negativeReviews}\n`;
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
          subtitle="Real-time analytics on reply speed, rating momentum, and customer satisfaction."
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
            className="rounded-full border border-border px-3.5 py-1.5 text-xs font-medium inline-flex items-center gap-1.5 hover:bg-muted transition shadow-xs"
          >
            <Download className="size-3.5" /> Export CSV
          </button>
        </div>
      </div>

      {loading ? (
        <div className="flex items-center justify-center p-16 text-muted-foreground">
          <Loader2 className="size-6 animate-spin mr-2" /> Computing analytics metrics...
        </div>
      ) : (
        <>
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
            <StatCard label="Reviews Received" value={totalReviews.toString()} trend="From PostgreSQL" />
            <StatCard label="Replies Posted" value={repliesPosted.toString()} trend={`${Math.round((repliesPosted / (totalReviews || 1)) * 100)}% coverage`} />
            <StatCard label="Average Rating" value={avgRating} trend="Customer CSAT" />
            <StatCard label="Avg Response Velocity" value={avgResponseTime} trend="Fast response" />
          </div>

          <div className="grid lg:grid-cols-3 gap-6 mb-6">
            <div className="card-soft p-6 lg:col-span-2 border border-border/80">
              <div className="flex items-center justify-between mb-4">
                <h3 className="font-serif text-xl font-semibold">Reply Velocity & Volume</h3>
                <span className="text-xs text-muted-foreground">Trend across period segments</span>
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
                  <YAxis stroke="hsl(var(--muted-foreground))" fontSize={12} />
                  <Tooltip contentStyle={{ background: "hsl(var(--card))", border: "1px solid hsl(var(--border))", borderRadius: 12 }} />
                  <Area type="monotone" dataKey="replies" stroke="hsl(var(--primary))" fill="url(#velocity)" strokeWidth={2} />
                </AreaChart>
              </ResponsiveContainer>
            </div>

            <div className="card-soft p-6 border border-border/80">
              <h3 className="font-serif text-xl font-semibold mb-2">AI Tone Usage</h3>
              <p className="text-xs text-muted-foreground mb-4">Distribution of brand tones applied</p>
              <ResponsiveContainer width="100%" height={190}>
                <PieChart>
                  <Pie data={tones} dataKey="value" innerRadius={45} outerRadius={75} paddingAngle={4}>
                    {tones.map((_, i) => (
                      <Cell key={i} fill={COLORS[i % COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip contentStyle={{ background: "hsl(var(--card))", border: "1px solid hsl(var(--border))", borderRadius: 12 }} />
                </PieChart>
              </ResponsiveContainer>
              <div className="grid grid-cols-2 gap-2 mt-2">
                {tones.map((t, i) => (
                  <div key={t.name} className="flex items-center gap-2 text-xs">
                    <span className="size-2.5 rounded-full shrink-0" style={{ background: COLORS[i % COLORS.length] }} />
                    <span className="text-muted-foreground truncate">{t.name}</span>
                    <span className="ml-auto font-mono font-semibold">{t.value}</span>
                  </div>
                ))}
              </div>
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
                        <td className="py-3 text-right font-mono">{l.totalReviews}</td>
                        <td className="py-3 text-right font-semibold text-foreground">{l.rating.toFixed(1)}★</td>
                        <td className="py-3 text-right font-mono text-muted-foreground">{l.pendingReplies}</td>
                        <td className="py-3 text-right font-mono font-semibold text-destructive">{l.negativeReviews}</td>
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
