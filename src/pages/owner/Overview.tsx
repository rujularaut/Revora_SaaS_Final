import { StatCard, PageHeader } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { Star, MessageSquare, AlertCircle, CheckCircle2, Bot, Clock, MapPin, ThumbsUp } from "lucide-react";
import { reviewsTrend, ratingDistribution } from "@/lib/mock-data";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis, Cell } from "recharts";

const onboarding = [
  { t: "Complete profile", done: true },
  { t: "Choose plan", done: true },
  { t: "Connect Google Business Profile", done: true },
  { t: "Select locations", done: true },
  { t: "Select AI tone", done: true },
  { t: "Create templates", done: false },
  { t: "Configure auto-reply rules", done: false },
  { t: "Add WhatsApp/SMS number", done: false },
  { t: "Send test approval message", done: false },
];

const activity = [
  { who: "Anita Desai", what: "left a 1★ review", where: "Glow Salon — Pune", when: "12m ago", tone: "negative" as const },
  { who: "AI", what: "drafted a reply for Eleanor Vance", where: "Glow Salon — Pune", when: "1h ago", tone: "default" as const },
  { who: "You", what: "approved reply on WhatsApp", where: "Bloom Café — Mumbai", when: "2h ago", tone: "positive" as const },
  { who: "System", what: "posted reply to Google", where: "Vital Clinic — Bengaluru", when: "3h ago", tone: "posted" as const },
  { who: "Sara Iyer", what: "left a 5★ review", where: "Bloom Café — Mumbai", when: "5h ago", tone: "positive" as const },
];

export default function Overview() {
  return (
    <>
      <PageHeader title="Good morning, Aarav" subtitle="Here's how your reputation is doing today." />
      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard label="Total Reviews" value="1,180" trend="+62 this week" icon={Star} />
        <StatCard label="Average Rating" value="4.82" hint="across 4 locations" icon={ThumbsUp} />
        <StatCard label="Pending Replies" value="18" hint="awaiting your YES" icon={Clock} />
        <StatCard label="Negative Reviews" value="7" hint="last 30 days" icon={AlertCircle} />
        <StatCard label="Replies Posted" value="1,062" trend="+58 this week" icon={CheckCircle2} />
        <StatCard label="Auto-Replies" value="412" hint="38% of replies" icon={Bot} />
        <StatCard label="WhatsApp Pending" value="3" hint="messages out" icon={MessageSquare} />
        <StatCard label="Locations" value="4 / 4" hint="all connected" icon={MapPin} />
      </div>

      <div className="grid lg:grid-cols-3 gap-4 mt-6">
        <div className="card-soft p-6 lg:col-span-2">
          <div className="flex items-center justify-between mb-4">
            <h3 className="font-serif text-xl">Reviews & Replies</h3>
            <span className="text-xs text-muted-foreground">Last 6 weeks</span>
          </div>
          <ResponsiveContainer width="100%" height={260}>
            <AreaChart data={reviewsTrend}>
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
            <BarChart data={ratingDistribution} layout="vertical">
              <XAxis type="number" hide />
              <YAxis type="category" dataKey="rating" stroke="hsl(var(--muted-foreground))" fontSize={12} axisLine={false} tickLine={false} />
              <Tooltip contentStyle={{ background: "hsl(var(--card))", border: "1px solid hsl(var(--border))", borderRadius: 12 }} />
              <Bar dataKey="count" radius={[0, 6, 6, 0]}>
                {ratingDistribution.map((_, i) => (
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
            {activity.map((a, i) => (
              <li key={i} className="flex items-start gap-3 py-2 border-b border-border/50 last:border-0">
                <StatusBadge tone={a.tone}>{a.tone === "posted" ? "POSTED" : a.tone}</StatusBadge>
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
  );
}
