import { useEffect, useState } from "react";
import { PageHeader, StatCard } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis, PieChart, Pie, Cell } from "recharts";
import { Users, IndianRupee, Loader2 } from "lucide-react";
import { apiClient } from "@/lib/api";

const COLORS = ["hsl(var(--bloom))", "hsl(var(--teal))", "hsl(var(--gold))"];

interface AdminOverviewData {
  total_users: number;
  active_paid: number;
  trial_users: number;
  cancelled_users: number;
  total_businesses: number;
  total_locations: number;
  reviews_per_month: number;
  replies_per_month: number;
  monthly_revenue_inr: number;
  razorpay_revenue_inr: number;
  net_profit_inr: number;
  recent_signups: Array<{
    id: string;
    name: string;
    email: string;
    role: string;
    business_name?: string;
    status: string;
  }>;
}

export default function AdminOverview() {
  const [data, setData] = useState<AdminOverviewData | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function load() {
      try {
        const res = await apiClient<AdminOverviewData>("/admin/overview");
        setData(res);
      } catch (err) {
        console.error("Failed to load admin overview:", err);
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  const totalUsers = data?.total_users ?? 0;
  const activePaid = data?.active_paid ?? 0;
  const trialUsers = data?.trial_users ?? 0;
  const cancelledUsers = data?.cancelled_users ?? 0;
  const businesses = data?.total_businesses ?? 0;
  const locations = data?.total_locations ?? 0;
  const reviewsCount = data?.reviews_per_month ?? 0;
  const repliesCount = data?.replies_per_month ?? 0;
  const monthlyRevenue = data?.monthly_revenue_inr ? `₹${(data.monthly_revenue_inr / 100000).toFixed(2)}L` : "₹0";
  const razorpay = data?.razorpay_revenue_inr ? `₹${(data.razorpay_revenue_inr / 100000).toFixed(2)}L` : "₹0";
  const netProfit = data?.net_profit_inr ? `₹${(data.net_profit_inr / 100000).toFixed(2)}L` : "₹0";
  const signups = data?.recent_signups || [];

  const revenueChartData = data ? [{ month: "Current", razorpay: Math.max(data.razorpay_revenue_inr, 0) }] : [];
  const growthChartData = data ? [{ month: "Current", users: totalUsers }] : [];
  const planDistribution = data ? [
    { name: "Active", value: activePaid },
    { name: "Trial", value: trialUsers },
    { name: "Cancelled", value: cancelledUsers },
  ] : [];

  return (
    <>
      <PageHeader title="Founder console" subtitle="Platform-wide health, revenue and AI cost." />

      {loading ? (
        <div className="flex items-center justify-center p-12 text-muted-foreground">
          <Loader2 className="size-6 animate-spin mr-2" /> Loading founder console...
        </div>
      ) : (
        <>
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
            <StatCard label="Total Users" value={totalUsers.toString()} trend="Live" icon={Users} />
            <StatCard label="Active Paid" value={activePaid.toString()} hint="paid subscribers" />
            <StatCard label="Trial Users" value={trialUsers.toString()} hint="active trial" />
            <StatCard label="Cancelled" value={cancelledUsers.toString()} hint="last 30 days" />
            <StatCard label="Businesses" value={businesses.toString()} hint="connected" />
            <StatCard label="Locations" value={locations.toString()} trend="Live" />
            <StatCard label="Reviews / mo" value={reviewsCount.toString()} trend="Live" />
            <StatCard label="Replies / mo" value={repliesCount.toString()} trend="Live" />
            <StatCard label="Monthly Revenue" value={monthlyRevenue} trend="Live" icon={IndianRupee} />
            <StatCard label="Razorpay" value={razorpay} hint="platform share" />
            <StatCard label="Net Profit" value={netProfit} trend="Live" />
          </div>

          <div className="grid lg:grid-cols-3 gap-4 mb-6">
            <div className="card-soft p-6 lg:col-span-2">
              <h3 className="font-serif text-xl mb-4">Revenue split (₹)</h3>
              <ResponsiveContainer width="100%" height={280}>
                <BarChart data={revenueChartData}>
                  <CartesianGrid stroke="hsl(var(--border))" strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="month" stroke="hsl(var(--muted-foreground))" fontSize={12} />
                  <YAxis stroke="hsl(var(--muted-foreground))" fontSize={12} />
                  <Tooltip contentStyle={{ background: "hsl(var(--card))", border: "1px solid hsl(var(--border))", borderRadius: 12 }} />
                  <Bar dataKey="razorpay" stackId="a" fill="hsl(var(--bloom))" radius={[0, 0, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <div className="card-soft p-6">
              <h3 className="font-serif text-xl mb-4">Plan distribution</h3>
              {planDistribution.length === 0 ? (
                <div className="text-sm text-muted-foreground">No subscription data yet.</div>
              ) : (
                <>
                  <ResponsiveContainer width="100%" height={220}>
                    <PieChart>
                      <Pie data={planDistribution} dataKey="value" innerRadius={50} outerRadius={85} paddingAngle={3}>
                        {planDistribution.map((_, i) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}
                      </Pie>
                      <Tooltip />
                    </PieChart>
                  </ResponsiveContainer>
                  <div className="space-y-1">
                    {planDistribution.map((p, i) => (
                      <div key={p.name} className="flex items-center gap-2 text-xs">
                        <span className="size-2 rounded-full" style={{ background: COLORS[i % COLORS.length] }} />
                        <span>{p.name}</span><span className="ml-auto tabular-nums">{p.value}</span>
                      </div>
                    ))}
                  </div>
                </>
              )}
            </div>
          </div>

          <div className="card-soft p-6 mb-6">
            <h3 className="font-serif text-xl mb-4">User growth</h3>
            <ResponsiveContainer width="100%" height={220}>
              <AreaChart data={growthChartData}>
                <defs>
                  <linearGradient id="ug" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="hsl(var(--bloom))" stopOpacity={0.3} />
                    <stop offset="100%" stopColor="hsl(var(--bloom))" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid stroke="hsl(var(--border))" strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="month" stroke="hsl(var(--muted-foreground))" fontSize={12} />
                <YAxis stroke="hsl(var(--muted-foreground))" fontSize={12} />
                <Tooltip contentStyle={{ background: "hsl(var(--card))", border: "1px solid hsl(var(--border))", borderRadius: 12 }} />
                <Area type="monotone" dataKey="users" stroke="hsl(var(--bloom))" fill="url(#ug)" strokeWidth={2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>

          <div className="grid lg:grid-cols-1 gap-4">
            <div className="card-soft overflow-hidden">
              <div className="px-5 py-4 border-b border-border"><h3 className="font-serif text-xl">Recent signups</h3></div>
              {signups.length === 0 ? (
                <div className="p-6 text-center text-sm text-muted-foreground">No signups yet.</div>
              ) : (
                signups.slice(0, 5).map((u) => (
                  <div key={u.id} className="px-5 py-3 border-b border-border/50 last:border-0 flex justify-between items-center text-sm">
                    <div>
                      <div className="font-medium">{u.name}</div>
                      <div className="text-xs text-muted-foreground">{u.email} {u.business_name ? `· ${u.business_name}` : ""}</div>
                    </div>
                    <StatusBadge tone={u.status.toLowerCase() as any}>{u.status}</StatusBadge>
                  </div>
                ))
              )}
            </div>
          </div>
        </>
      )}
    </>
  );
}
