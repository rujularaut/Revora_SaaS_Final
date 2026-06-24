import { PageHeader, StatCard } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { revenueTrend, userGrowth, planDistribution, adminUsers, adminPayments } from "@/lib/mock-data";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis, PieChart, Pie, Cell } from "recharts";
import { Users, IndianRupee, Bot, AlertTriangle } from "lucide-react";

const COLORS = ["hsl(var(--bloom))", "hsl(var(--teal))", "hsl(var(--gold))"];

export default function AdminOverview() {
  return (
    <>
      <PageHeader title="Founder console" subtitle="Platform-wide health, revenue and AI cost." />

      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        <StatCard label="Total Users" value="562" trend="+24% MoM" icon={Users} />
        <StatCard label="Active Paid" value="438" hint="78% of base" />
        <StatCard label="Trial Users" value="86" hint="conversion 31%" />
        <StatCard label="Cancelled" value="38" hint="last 30 days" />
        <StatCard label="Businesses" value="498" hint="connected" />
        <StatCard label="Locations" value="1,142" trend="+186" />
        <StatCard label="Reviews / mo" value="38.4k" trend="+22%" />
        <StatCard label="Replies / mo" value="34.1k" trend="+19%" />
        <StatCard label="Monthly Revenue" value="₹5.99L" trend="+18%" icon={IndianRupee} />
        <StatCard label="Razorpay" value="₹4.01L" hint="67%" />
        <StatCard label="Stripe" value="$1,980" hint="33%" />
        <StatCard label="Net Profit" value="₹4.42L" trend="+21%" />
      </div>

      <div className="grid lg:grid-cols-3 gap-4 mb-6">
        <div className="card-soft p-6 lg:col-span-2">
          <h3 className="font-serif text-xl mb-4">Revenue split (₹)</h3>
          <ResponsiveContainer width="100%" height={280}>
            <BarChart data={revenueTrend}>
              <CartesianGrid stroke="hsl(var(--border))" strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="month" stroke="hsl(var(--muted-foreground))" fontSize={12} />
              <YAxis stroke="hsl(var(--muted-foreground))" fontSize={12} />
              <Tooltip contentStyle={{ background: "hsl(var(--card))", border: "1px solid hsl(var(--border))", borderRadius: 12 }} />
              <Bar dataKey="razorpay" stackId="a" fill="hsl(var(--bloom))" radius={[0, 0, 0, 0]} />
              <Bar dataKey="stripe" stackId="a" fill="hsl(var(--teal))" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
        <div className="card-soft p-6">
          <h3 className="font-serif text-xl mb-4">Plan distribution</h3>
          <ResponsiveContainer width="100%" height={220}>
            <PieChart>
              <Pie data={planDistribution} dataKey="value" innerRadius={50} outerRadius={85} paddingAngle={3}>
                {planDistribution.map((_, i) => <Cell key={i} fill={COLORS[i]} />)}
              </Pie>
              <Tooltip />
            </PieChart>
          </ResponsiveContainer>
          <div className="space-y-1">
            {planDistribution.map((p, i) => (
              <div key={p.name} className="flex items-center gap-2 text-xs">
                <span className="size-2 rounded-full" style={{ background: COLORS[i] }} />
                <span>{p.name}</span><span className="ml-auto tabular-nums">{p.value}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="card-soft p-6 mb-6">
        <h3 className="font-serif text-xl mb-4">User growth</h3>
        <ResponsiveContainer width="100%" height={220}>
          <AreaChart data={userGrowth}>
            <defs><linearGradient id="ug" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="hsl(var(--bloom))" stopOpacity={0.3} /><stop offset="100%" stopColor="hsl(var(--bloom))" stopOpacity={0} /></linearGradient></defs>
            <CartesianGrid stroke="hsl(var(--border))" strokeDasharray="3 3" vertical={false} />
            <XAxis dataKey="month" stroke="hsl(var(--muted-foreground))" fontSize={12} />
            <YAxis stroke="hsl(var(--muted-foreground))" fontSize={12} />
            <Tooltip contentStyle={{ background: "hsl(var(--card))", border: "1px solid hsl(var(--border))", borderRadius: 12 }} />
            <Area type="monotone" dataKey="users" stroke="hsl(var(--bloom))" fill="url(#ug)" strokeWidth={2} />
          </AreaChart>
        </ResponsiveContainer>
      </div>

      <div className="grid lg:grid-cols-2 gap-4">
        <div className="card-soft overflow-hidden">
          <div className="px-5 py-4 border-b border-border"><h3 className="font-serif text-xl">Recent signups</h3></div>
          {adminUsers.slice(0, 5).map(u => (
            <div key={u.id} className="px-5 py-3 border-b border-border/50 last:border-0 flex justify-between items-center text-sm">
              <div><div className="font-medium">{u.name}</div><div className="text-xs text-muted-foreground">{u.email}</div></div>
              <StatusBadge tone={u.status.toLowerCase() as any}>{u.status}</StatusBadge>
            </div>
          ))}
        </div>
        <div className="card-soft overflow-hidden">
          <div className="px-5 py-4 border-b border-border"><h3 className="font-serif text-xl">Recent payments</h3></div>
          {adminPayments.slice(0, 5).map(p => (
            <div key={p.id} className="px-5 py-3 border-b border-border/50 last:border-0 flex justify-between items-center text-sm">
              <div><div className="font-medium">{p.customer}</div><div className="text-xs text-muted-foreground">{p.business} · {p.provider}</div></div>
              <div className="text-right"><div className="tabular-nums font-medium">{p.currency === "INR" ? "₹" : "$"}{p.amount}</div><StatusBadge tone={p.status.toLowerCase() as any}>{p.status}</StatusBadge></div>
            </div>
          ))}
        </div>
      </div>
    </>
  );
}
