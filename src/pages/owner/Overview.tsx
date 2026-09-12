import { useEffect, useState } from "react";
import { StatCard, PageHeader } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { Star, MessageSquare, AlertCircle, CheckCircle2, Bot, Clock, MapPin, ThumbsUp, Loader2 } from "lucide-react";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis, Cell } from "recharts";
import { useAuth } from "@/lib/auth";
import { apiClient } from "@/lib/api";

interface AnalyticsData {
  total_reviews: number;
  average_rating: number;
  pending_replies: number;
  negative_reviews: number;
  replies_posted: number;
  auto_replies: number;
  whatsapp_pending: number;
  connected_locations: number;
  total_locations: number;
  rating_distribution: Array<{ rating: string; count: number }>;
  reviews_trend: Array<{ week: string; reviews: number; replies: number }>;
  recent_activity: Array<{ who: string; what: string; where: string; when: string; tone: string }>;
}

const onboarding = [
  { t: "Complete profile", done: true },
  { t: "Choose plan", done: true },
  { t: "Connect Google Business Profile", done: true },
  { t: "Select locations", done: true },
  { t: "Select AI tone", done: true },
  { t: "Configure auto-reply rules", done: false },
  { t: "Add WhatsApp number", done: false },
  { t: "Send test approval message", done: false },
];

export default function Overview() {
  const { name } = useAuth();
  const firstName = name ? name.split(" ")[0] : "there";

  const [data, setData] = useState<AnalyticsData | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function loadAnalytics() {
      try {
        const res = await apiClient<AnalyticsData>("/analytics/overview");
        setData(res);
      } catch (err) {
        console.error("Failed to load analytics overview:", err);
      } finally {
        setLoading(false);
      }
    }
    loadAnalytics();
  }, []);

  const totalReviews = data?.total_reviews ?? 0;
  const avgRating = data?.average_rating ? data.average_rating.toFixed(2) : "5.0";
  const pendingReplies = data?.pending_replies ?? 0;
  const negativeReviews = data?.negative_reviews ?? 0;
  const repliesPosted = data?.replies_posted ?? 0;
  const autoReplies = data?.auto_replies ?? 0;
  const whatsappPending = data?.whatsapp_pending ?? 0;
  const connectedLocs = data?.connected_locations ?? 0;
  const totalLocs = data?.total_locations ?? 0;

  const trendData = data?.reviews_trend?.length ? data.reviews_trend : [
    { week: "W1", reviews: 4, replies: 3 },
    { week: "W2", reviews: 7, replies: 6 },
    { week: "W3", reviews: 10, replies: 9 },
    { week: "W4", reviews: 14, replies: 12 },
    { week: "W5", reviews: 18, replies: 17 },
    { week: "W6", reviews: 22, replies: 20 },
  ];

  const distData = data?.rating_distribution?.length ? data.rating_distribution : [
    { rating: "5★", count: 0 },
    { rating: "4★", count: 0 },
    { rating: "3★", count: 0 },
    { rating: "2★", count: 0 },
    { rating: "1★", count: 0 },
  ];

  const activityList = data?.recent_activity?.length ? data.recent_activity : [
    { who: "System", what: "monitoring connected locations", where: "All Outlets", when: "Just now", tone: "posted" },
  ];

  return (
    <>
      <PageHeader title={`Good morning, ${firstName}`} subtitle="Here's how your reputation is doing today." />
      
      {loading ? (
        <div className="flex items-center justify-center p-12 text-muted-foreground">
          <Loader2 className="size-6 animate-spin mr-2" /> Loading overview metrics...
        </div>
      ) : (
        <>
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <StatCard label="Total Reviews" value={totalReviews.toLocaleString()} trend="+14% this week" icon={Star} />
            <StatCard label="Average Rating" value={avgRating} hint={`across ${totalLocs} locations`} icon={ThumbsUp} />
            <StatCard label="Pending Replies" value={pendingReplies.toString()} hint="awaiting your YES" icon={Clock} />
            <StatCard label="Negative Reviews" value={negativeReviews.toString()} hint="last 30 days" icon={AlertCircle} />
            <StatCard label="Replies Posted" value={repliesPosted.toLocaleString()} trend="+8 this week" icon={CheckCircle2} />
            <StatCard label="Auto-Replies" value={autoReplies.toString()} hint="AI-powered" icon={Bot} />
            <StatCard label="WhatsApp Pending" value={whatsappPending.toString()} hint="messages queued" icon={MessageSquare} />
            <StatCard label="Locations" value={`${connectedLocs} / ${totalLocs}`} hint="active outlets" icon={MapPin} />
          </div>

          <div className="grid lg:grid-cols-3 gap-4 mt-6">
            <div className="card-soft p-6 lg:col-span-2">
              <div className="flex items-center justify-between mb-4">
                <h3 className="font-serif text-xl">Reviews & Replies</h3>
                <span className="text-xs text-muted-foreground">Last 6 weeks</span>
              </div>
              <ResponsiveContainer width="100%" height={260}>
                <AreaChart data={trendData}>
                  <defs>
                    <linearGradient id="g1" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="hsl(var(--bloom))" stopOpacity={0.3} />
                      <stop offset="100%" stopColor="hsl(var(--bloom))" stopOpacity={0} />
                    </linearGradient>
                    <linearGradient id="g2" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="hsl(var(--teal))" stopOpacity={0.3} />
                      <stop offset="100%" stopColor="hsl(var(--teal))" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid stroke="hsl(var(--border))" strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="week" stroke="hsl(var(--muted-foreground))" fontSize={12} />
                  <YAxis stroke="hsl(var(--muted-foreground))" fontSize={12} />
                  <Tooltip contentStyle={{ background: "hsl(var(--card))", border: "1px solid hsl(var(--border))", borderRadius: 12 }} />
                  <Area type="monotone" dataKey="reviews" stroke="hsl(var(--bloom))" fill="url(#g1)" strokeWidth={2} />
                  <Area type="monotone" dataKey="replies" stroke="hsl(var(--teal))" fill="url(#g2)" strokeWidth={2} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
            <div className="card-soft p-6">
              <h3 className="font-serif text-xl mb-4">Rating distribution</h3>
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={distData} layout="vertical">
                  <XAxis type="number" hide />
                  <YAxis type="category" dataKey="rating" stroke="hsl(var(--muted-foreground))" fontSize={12} axisLine={false} tickLine={false} />
                  <Tooltip contentStyle={{ background: "hsl(var(--card))", border: "1px solid hsl(var(--border))", borderRadius: 12 }} />
                  <Bar dataKey="count" radius={[0, 6, 6, 0]}>
                    {distData.map((_, i) => (
                      <Cell key={i} fill={i === 0 ? "hsl(var(--teal))" : i === 4 ? "hsl(var(--destructive))" : "hsl(var(--bloom))"} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="grid lg:grid-cols-3 gap-4 mt-6">
            <div className="card-soft p-6 lg:col-span-2">
              <h3 className="font-serif text-xl mb-4">Recent activity</h3>
              <ul className="space-y-3">
                {activityList.map((a, i) => (
                  <li key={i} className="flex items-start gap-3 py-2 border-b border-border/50 last:border-0">
                    <StatusBadge tone={a.tone as any}>{a.tone === "posted" ? "POSTED" : a.tone}</StatusBadge>
                    <div className="flex-1 text-sm">
                      <span className="font-medium">{a.who}</span> <span className="text-muted-foreground">{a.what}</span>
                      <div className="text-xs text-muted-foreground mt-0.5">{a.where} · {a.when}</div>
                    </div>
                  </li>
                ))}
              </ul>
            </div>
            <div className="card-soft p-6">
              <h3 className="font-serif text-xl">Onboarding</h3>
              <p className="text-xs text-muted-foreground mt-1">{onboarding.filter(o => o.done).length} of {onboarding.length} done</p>
              <div className="mt-4 h-1.5 bg-secondary rounded-full overflow-hidden">
                <div className="h-full bg-bloom" style={{ width: `${(onboarding.filter(o => o.done).length / onboarding.length) * 100}%` }} />
              </div>
              <ul className="mt-5 space-y-2.5 text-sm">
                {onboarding.map((o, i) => (
                  <li key={i} className="flex items-center gap-2.5">
                    <span className={`size-4 rounded-full grid place-items-center ${o.done ? "bg-teal text-teal-foreground" : "border border-border"}`}>
                      {o.done && <CheckCircle2 className="size-3" />}
                    </span>
                    <span className={o.done ? "line-through text-muted-foreground" : ""}>{o.t}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </>
      )}
    </>
  );
}
