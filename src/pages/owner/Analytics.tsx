import { useEffect, useState } from "react";
import { PageHeader, StatCard } from "@/components/dashboard/StatCard";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis, PieChart, Pie, Cell } from "recharts";
import { apiClient } from "@/lib/api";
import { Loader2 } from "lucide-react";

const COLORS = ["hsl(var(--bloom))", "hsl(var(--teal))", "hsl(var(--gold))", "hsl(var(--info))"];

interface AnalyticsOverview {
  total_reviews: number;
  average_rating: number;
  replies_posted: number;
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

export default function Analytics() {
  const [data, setData] = useState<AnalyticsOverview | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function load() {
      try {
        const res = await apiClient<AnalyticsOverview>("/analytics/overview");
        setData(res);
      } catch (err) {
        console.error("Failed to load analytics:", err);
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  const totalReviews = data?.total_reviews ?? 0;
  const repliesPosted = data?.replies_posted ?? 0;
  const avgRating = data?.average_rating ? data.average_rating.toFixed(2) : "5.0";
  const trend = data?.reviews_trend || [];
  const tones = data?.tone_usage || [
    { name: "Warm", value: 0 },
    { name: "Professional", value: 0 },
    { name: "Apologetic", value: 0 },
    { name: "Friendly", value: 0 },
  ];
  const locations = data?.locations_performance || [];

  return (
    <>
      <PageHeader title="Analytics" subtitle="Weekly and monthly view of your reputation performance." />
      
      {loading ? (
        <div className="flex items-center justify-center p-12 text-muted-foreground">
          <Loader2 className="size-6 animate-spin mr-2" /> Loading analytics data...
        </div>
      ) : (
        <>
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
            <StatCard label="Reviews received" value={totalReviews.toString()} trend="+12%" />
            <StatCard label="Replies posted" value={repliesPosted.toString()} trend="+9%" />
            <StatCard label="Avg rating" value={avgRating} trend="+0.14" />
            <StatCard label="Avg response time" value="42m" trend="-18%" />
          </div>

          <div className="grid lg:grid-cols-3 gap-4 mb-6">
            <div className="card-soft p-6 lg:col-span-2">
              <h3 className="font-serif text-xl mb-4">Reply velocity</h3>
              <ResponsiveContainer width="100%" height={260}>
                <AreaChart data={trend}>
                  <defs>
                    <linearGradient id="velocity" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="hsl(var(--bloom))" stopOpacity={0.3} />
                      <stop offset="100%" stopColor="hsl(var(--bloom))" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid stroke="hsl(var(--border))" strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="week" stroke="hsl(var(--muted-foreground))" fontSize={12} />
                  <YAxis stroke="hsl(var(--muted-foreground))" fontSize={12} />
                  <Tooltip contentStyle={{ background: "hsl(var(--card))", border: "1px solid hsl(var(--border))", borderRadius: 12 }} />
                  <Area type="monotone" dataKey="replies" stroke="hsl(var(--bloom))" fill="url(#velocity)" strokeWidth={2} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
            <div className="card-soft p-6">
              <h3 className="font-serif text-xl mb-4">Tone usage</h3>
              <ResponsiveContainer width="100%" height={260}>
                <PieChart>
                  <Pie data={tones} dataKey="value" innerRadius={50} outerRadius={80} paddingAngle={3}>
                    {tones.map((_, i) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}
                  </Pie>
                  <Tooltip contentStyle={{ background: "hsl(var(--card))", border: "1px solid hsl(var(--border))", borderRadius: 12 }} />
                </PieChart>
              </ResponsiveContainer>
              <div className="grid grid-cols-2 gap-2 mt-2">
                {tones.map((t, i) => (
                  <div key={t.name} className="flex items-center gap-2 text-xs">
                    <span className="size-2 rounded-full" style={{ background: COLORS[i % COLORS.length] }} />
                    <span className="text-muted-foreground">{t.name}</span>
                    <span className="ml-auto tabular-nums">{t.value}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>

          <div className="card-soft p-6">
            <h3 className="font-serif text-xl mb-4">Location performance</h3>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="text-xs uppercase tracking-wider text-muted-foreground border-b border-border">
                  <tr>
                    <th className="text-left py-2 font-bold">Location</th>
                    <th className="text-right py-2 font-bold">Reviews</th>
                    <th className="text-right py-2 font-bold">Rating</th>
                    <th className="text-right py-2 font-bold">Pending</th>
                    <th className="text-right py-2 font-bold">Negative</th>
                  </tr>
                </thead>
                <tbody>
                  {locations.length === 0 ? (
                    <tr>
                      <td colSpan={5} className="py-6 text-center text-muted-foreground">
                        No location data available yet.
                      </td>
                    </tr>
                  ) : (
                    locations.map(l => (
                      <tr key={l.id} className="border-b border-border/50 last:border-0">
                        <td className="py-3">{l.name}</td>
                        <td className="py-3 text-right tabular-nums">{l.totalReviews}</td>
                        <td className="py-3 text-right tabular-nums">{l.rating.toFixed(1)}</td>
                        <td className="py-3 text-right tabular-nums">{l.pendingReplies}</td>
                        <td className="py-3 text-right tabular-nums text-destructive">{l.negativeReviews}</td>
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
