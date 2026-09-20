import { PageHeader, StatCard, EmptyState } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis, PieChart, Pie, Cell } from "recharts";
import { Users, IndianRupee, Inbox } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";

const COLORS = ["hsl(var(--bloom))", "hsl(var(--teal))", "hsl(var(--gold))"];

export default function AdminOverview() {
  const { data: stats } = useQuery({
    queryKey: ["admin-stats"],
    queryFn: api.getAdminStats,
    refetchInterval: 5000,
  });

  const { data: users = [] } = useQuery({
    queryKey: ["admin-users"],
    queryFn: api.getAdminUsers,
    refetchInterval: 5000,
  });

  const totalUsers = stats?.total_users ?? 0;
  const totalBusinesses = stats?.total_businesses ?? 0;
  const activePaid = stats?.active_subscriptions ?? 0;
  const monthlyRevenueInr = stats?.monthly_revenue_inr ? stats.monthly_revenue_inr / 100 : 0;

  return (
    <>
      <PageHeader title="Founder console" subtitle="Platform-wide health, revenue and AI cost." />

      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        <StatCard label="Total Users" value={totalUsers} icon={Users} />
        <StatCard label="Active Paid" value={activePaid} />
        <StatCard label="Trial Users" value={0} />
        <StatCard label="Cancelled" value={0} />
        <StatCard label="Businesses" value={totalBusinesses} />
        <StatCard label="Locations" value={0} />
        <StatCard label="Reviews / mo" value={0} />
        <StatCard label="Replies / mo" value={0} />
        <StatCard 
          label="Monthly Revenue" 
          value={monthlyRevenueInr > 0 ? `₹${monthlyRevenueInr.toLocaleString()}` : "₹0"} 
          icon={IndianRupee} 
        />
        <StatCard label="Razorpay" value={monthlyRevenueInr > 0 ? `₹${monthlyRevenueInr.toLocaleString()}` : "₹0"} />
        <StatCard label="Net Profit" value="₹0" />
      </div>

      <div className="grid lg:grid-cols-3 gap-4 mb-6">
        <div className="card-soft p-6 lg:col-span-2">
          <h3 className="font-serif text-xl mb-4">Revenue split (₹)</h3>
          <EmptyState 
            title="No revenue data" 
            message="Revenue trends will plot here as soon as transactions are processed." 
          />
        </div>
        <div className="card-soft p-6">
          <h3 className="font-serif text-xl mb-4">Plan distribution</h3>
          <EmptyState 
            title="No subscribers yet" 
            message="Active subscription plans will be charted here." 
          />
        </div>
      </div>

      <div className="card-soft p-6 mb-6">
        <h3 className="font-serif text-xl mb-4">User growth</h3>
        <EmptyState 
          title="No growth history" 
          message="User sign-up trends over time will display here." 
        />
      </div>

      <div className="grid lg:grid-cols-2 gap-4">
        <div className="card-soft overflow-hidden">
          <div className="px-5 py-4 border-b border-border">
            <h3 className="font-serif text-xl">Recent signups</h3>
          </div>
          {users.length === 0 ? (
            <div className="p-8 text-center text-sm text-muted-foreground">
              No registered users in the database yet.
            </div>
          ) : (
            users.slice(0, 5).map(u => (
              <div key={u.id} className="px-5 py-3 border-b border-border/50 last:border-0 flex justify-between items-center text-sm">
                <div>
                  <div className="font-medium">{u.full_name}</div>
                  <div className="text-xs text-muted-foreground">{u.email}</div>
                </div>
                <StatusBadge tone={u.is_active ? "active" : "failed"}>
                  {u.is_active ? "Active" : "Inactive"}
                </StatusBadge>
              </div>
            ))
          )}
        </div>

        <div className="card-soft overflow-hidden">
          <div className="px-5 py-4 border-b border-border">
            <h3 className="font-serif text-xl">Recent payments</h3>
          </div>
          <div className="p-8 text-center text-sm text-muted-foreground">
            No transactions processed yet.
          </div>
        </div>
      </div>
    </>
  );
}
