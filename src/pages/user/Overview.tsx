import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { StatCard, PageHeader } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { Star, MessageSquare, AlertCircle, CheckCircle2, Bot, Clock, MapPin, ThumbsUp, Loader2, RotateCw, ArrowRight } from "lucide-react";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis, Cell } from "recharts";
import { useAuth } from "@/lib/auth";
import { apiClient } from "@/lib/api";
import { toast } from "sonner";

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
  avg_response_time?: string;
  rating_distribution: Array<{ rating: string; count: number }>;
  reviews_trend: Array<{ week: string; reviews: number; replies: number }>;
  recent_activity: Array<{ who: string; what: string; where: string; when: string; tone: string }>;
  onboarding?: {
    connect_google: boolean;
    customize_ai: boolean;
    setup_whatsapp: boolean;
    first_reply: boolean;
  };
}

export default function Overview() {
  const { name } = useAuth();
  const navigate = useNavigate();
  const firstName = name ? name.split(" ")[0] : "there";

  const [data, setData] = useState<AnalyticsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const loadAnalytics = useCallback(async (showToast = false) => {
    try {
      if (showToast) setRefreshing(true);
      const res = await apiClient<AnalyticsData>("/analytics/overview");
      setData(res);
      if (showToast) toast.success("Dashboard metrics refreshed!");
    } catch (err) {
      // Keep whatever is already on screen; the page must never crash on a failed
      // refresh, and the onboarding flags simply stay as last known.
      console.error("Failed to load analytics overview:", err);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    loadAnalytics();
  }, [loadAnalytics]);

  // Re-fetch when the window regains focus so a setup action finished elsewhere (or
  // a browser-back navigation) is reflected without a full page reload. This mirrors
  // the focus-refresh DashboardShell already uses for the notification bell, so it
  // adds no polling, no new dependency and no new state store.
  useEffect(() => {
    const onFocus = () => {
      loadAnalytics();
    };
    window.addEventListener("focus", onFocus);
    return () => window.removeEventListener("focus", onFocus);
  }, [loadAnalytics]);

  const totalReviews = data?.total_reviews ?? 0;
  const avgRating = data?.average_rating ? data.average_rating.toFixed(2) : "5.0";
  const pendingReplies = data?.pending_replies ?? 0;
  const negativeReviews = data?.negative_reviews ?? 0;
  const repliesPosted = data?.replies_posted ?? 0;
  const autoReplies = data?.auto_replies ?? 0;
  const whatsappPending = data?.whatsapp_pending ?? 0;
  const connectedLocs = data?.connected_locations ?? 0;
  const totalLocs = data?.total_locations ?? 0;

  const trendData = data?.reviews_trend || [];
  const distData = data?.rating_distribution || [];
  const activityList = data?.recent_activity || [];

  // Every flag comes from the server's /analytics/overview calculation. No local
  // fallbacks: those previously guessed from placeholder values (e.g. the signup
  // phone number) and could contradict what is actually stored in the database.
  const onboardingSteps = [
    { label: "Create Account & Business", done: true, link: "/app/settings" },
    { label: "Connect Business Location", done: !!data?.onboarding?.connect_google, link: "/app/locations" },
    { label: "Tune AI Reply Voice & Tone", done: !!data?.onboarding?.customize_ai, link: "/app/ai-replies" },
    { label: "Setup WhatsApp Notification Phone", done: !!data?.onboarding?.setup_whatsapp, link: "/app/whatsapp" },
    { label: "Approve or Post First Review Reply", done: !!data?.onboarding?.first_reply, link: "/app/reviews" },
  ];

  const completedSteps = onboardingSteps.filter((s) => s.done).length;

  return (
    <>
      <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4 mb-6">
        <PageHeader
          title={`Good day, ${firstName}`}
          subtitle="Here is your real-time review reputation and automated responses overview."
        />
        <button
          onClick={() => loadAnalytics(true)}
          disabled={refreshing || loading}
          className="self-start md:self-auto inline-flex items-center gap-1.5 px-3.5 py-2 rounded-full border border-border bg-card hover:bg-muted/60 text-xs font-medium transition shadow-xs"
        >
          <RotateCw className={`size-3.5 ${refreshing ? "animate-spin text-primary" : ""}`} />
          <span>{refreshing ? "Refreshing..." : "Refresh Data"}</span>
        </button>
      </div>

      {loading ? (
        <div className="flex items-center justify-center p-16 text-muted-foreground">
          <Loader2 className="size-6 animate-spin mr-2" /> Loading overview metrics...
        </div>
      ) : (
        <>
          {/* Stat Cards with Direct Interactive Navigation */}
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div onClick={() => navigate("/app/reviews")} className="cursor-pointer transition hover:opacity-90">
              <StatCard label="Total Reviews" value={totalReviews.toLocaleString()} trend="Live from DB" icon={Star} />
            </div>
            <div onClick={() => navigate("/app/reviews")} className="cursor-pointer transition hover:opacity-90">
              <StatCard label="Average Rating" value={avgRating} hint={`across ${totalLocs} location${totalLocs === 1 ? '' : 's'}`} icon={ThumbsUp} />
            </div>
            <div onClick={() => navigate("/app/reviews?status=new")} className="cursor-pointer transition hover:opacity-90">
              <StatCard label="Pending Replies" value={pendingReplies.toString()} hint="click to review & approve" icon={Clock} />
            </div>
            <div onClick={() => navigate("/app/alerts")} className="cursor-pointer transition hover:opacity-90">
              <StatCard label="Negative Reviews" value={negativeReviews.toString()} hint="urgent attention" icon={AlertCircle} />
            </div>
            <div onClick={() => navigate("/app/reviews?status=replied")} className="cursor-pointer transition hover:opacity-90">
              <StatCard label="Replies Posted" value={repliesPosted.toLocaleString()} trend={`${repliesPosted} handled`} icon={CheckCircle2} />
            </div>
            <div onClick={() => navigate("/app/ai-replies")} className="cursor-pointer transition hover:opacity-90">
              <StatCard label="Auto-Replies" value={autoReplies.toString()} hint="AI-assisted" icon={Bot} />
            </div>
            <div onClick={() => navigate("/app/whatsapp")} className="cursor-pointer transition hover:opacity-90">
              <StatCard label="WhatsApp Alerts" value={whatsappPending.toString()} hint="notification queue" icon={MessageSquare} />
            </div>
            <div onClick={() => navigate("/app/locations")} className="cursor-pointer transition hover:opacity-90">
              <StatCard label="Locations" value={`${connectedLocs} / ${totalLocs}`} hint="manage outlets" icon={MapPin} />
            </div>
          </div>

          <div className="grid lg:grid-cols-3 gap-4 mt-6">
            <div className="card-soft p-6 lg:col-span-2">
              <div className="flex items-center justify-between mb-4">
                <div>
                  <h3 className="font-serif text-xl">Reviews & Replies Trend</h3>
                  <span className="text-xs text-muted-foreground">Volume distribution across recent periods</span>
                </div>
              </div>
              <ResponsiveContainer width="100%" height={260}>
                <AreaChart data={trendData}>
                  <defs>
                    <linearGradient id="g1" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="hsl(var(--primary))" stopOpacity={0.3} />
                      <stop offset="100%" stopColor="hsl(var(--primary))" stopOpacity={0} />
                    </linearGradient>
                    <linearGradient id="g2" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="hsl(160 84% 39%)" stopOpacity={0.3} />
                      <stop offset="100%" stopColor="hsl(160 84% 39%)" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid stroke="hsl(var(--border))" strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="week" stroke="hsl(var(--muted-foreground))" fontSize={12} />
                  <YAxis stroke="hsl(var(--muted-foreground))" fontSize={12} />
                  <Tooltip contentStyle={{ background: "hsl(var(--card))", border: "1px solid hsl(var(--border))", borderRadius: 12 }} />
                  <Area type="monotone" dataKey="reviews" stroke="hsl(var(--primary))" fill="url(#g1)" strokeWidth={2} name="Reviews" />
                  <Area type="monotone" dataKey="replies" stroke="hsl(160 84% 39%)" fill="url(#g2)" strokeWidth={2} name="Replies" />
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
                      <Cell key={i} fill={i === 0 ? "hsl(160 84% 39%)" : i === 4 ? "hsl(var(--destructive))" : "hsl(var(--primary))"} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="grid lg:grid-cols-3 gap-4 mt-6">
            <div className="card-soft p-6 lg:col-span-2">
              <h3 className="font-serif text-xl mb-4">Recent activity</h3>
              {activityList.length === 0 ? (
                <div className="text-xs text-muted-foreground py-6 text-center">No recent activity logged yet.</div>
              ) : (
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
              )}
            </div>

            {/* Dynamic Onboarding Checklist */}
            <div className="card-soft p-6 flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between">
                  <h3 className="font-serif text-xl">Onboarding Setup</h3>
                  <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-primary/10 text-primary">
                    {completedSteps} / {onboardingSteps.length}
                  </span>
                </div>
                <p className="text-xs text-muted-foreground mt-1">Live configuration progress from your database</p>
                <div className="mt-3 h-1.5 bg-muted rounded-full overflow-hidden">
                  <div
                    className="h-full bg-primary transition-all duration-500"
                    style={{ width: `${(completedSteps / onboardingSteps.length) * 100}%` }}
                  />
                </div>
                <ul className="mt-4 space-y-2.5 text-xs">
                  {onboardingSteps.map((step, i) => (
                    <li key={i} className="flex items-center justify-between group">
                      <div className="flex items-center gap-2.5">
                        <span className={`size-4 rounded-full grid place-items-center ${step.done ? "bg-emerald-500 text-white" : "border border-border"}`}>
                          {step.done && <CheckCircle2 className="size-3" />}
                        </span>
                        <span className={step.done ? "line-through text-muted-foreground" : "font-medium text-foreground"}>
                          {step.label}
                        </span>
                      </div>
                      {!step.done && (
                        <Link to={step.link} className="text-primary hover:underline text-[11px] font-medium flex items-center gap-0.5">
                          Set up <ArrowRight className="size-3" />
                        </Link>
                      )}
                    </li>
                  ))}
                </ul>
              </div>

              {completedSteps === onboardingSteps.length && (
                <div className="mt-4 p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-600 text-xs text-center font-medium">
                  🎉 All onboarding tasks completed! Your account is running in full autopilot mode.
                </div>
              )}
            </div>
          </div>
        </>
      )}
    </>
  );
}
