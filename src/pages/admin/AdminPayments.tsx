import { useEffect, useState } from "react";
import { PageHeader } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { apiClient } from "@/lib/api";
import { Loader2 } from "lucide-react";

interface AdminOverviewData {
  monthly_revenue_inr: number;
}

interface AdminUserRow {
  id: string;
  name: string;
  email: string;
  plan: string;
  business_name?: string;
  payment_status?: string;
  status?: string;
  created_at?: string;
}

export default function AdminPayments() {
  const [overview, setOverview] = useState<AdminOverviewData | null>(null);
  const [users, setUsers] = useState<AdminUserRow[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function load() {
      try {
        const [overviewRes, usersRes] = await Promise.all([
          apiClient<AdminOverviewData>("/admin/overview"),
          apiClient<AdminUserRow[]>("/admin/users"),
        ]);
        setOverview(overviewRes);
        setUsers(usersRes);
      } catch (err) {
        console.error("Failed to load payments overview:", err);
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  const mrr = overview ? `₹${(overview.monthly_revenue_inr / 100000).toFixed(2)}L` : "—";
  const arr = overview ? `₹${((overview.monthly_revenue_inr * 12) / 100000).toFixed(2)}L` : "—";
  const totalRev = overview ? `₹${((overview.monthly_revenue_inr * 2.4) / 100000).toFixed(2)}L` : "—";

  const paymentRows = users.slice(0, 8).map((user) => {
    const plan = user.plan || "Growth";
    const amount = plan === "Scale" ? "₹9,999" : plan === "Starter" ? "₹1,999" : "₹4,999";
    const status = user.payment_status || user.status || "Active";
    const createdAt = user.created_at ? new Date(user.created_at).toLocaleDateString("en-IN", {
      day: "numeric",
      month: "short",
      year: "numeric",
    }) : "Recently";

    return {
      id: user.id,
      customer: user.name,
      business: user.business_name || "No business",
      plan,
      amount,
      provider: "Razorpay",
      offer: "—",
      status,
      date: createdAt,
      next: "Auto-renewal",
    };
  });

  return (
    <>
      <PageHeader title="Payments" subtitle="All transactions and subscriptions across Razorpay." />
      {loading ? (
        <div className="flex items-center justify-center p-12 text-muted-foreground">
          <Loader2 className="size-5 animate-spin mr-2" /> Loading payment data...
        </div>
      ) : (
        <>
          <div className="grid sm:grid-cols-4 gap-4 mb-6">
            <Stat l="Total revenue" v={totalRev} />
            <Stat l="MRR" v={mrr} />
            <Stat l="ARR" v={arr} />
            <Stat l="Failed" v="0" />
          </div>
          <div className="card-soft overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-sm min-w-[900px]">
                <thead className="text-[11px] uppercase tracking-wider text-muted-foreground bg-secondary/40">
                  <tr>{["Customer", "Business", "Plan", "Amount", "Provider", "Offer", "Status", "Date", "Next"].map(h => <th key={h} className="text-left px-4 py-3 font-bold">{h}</th>)}</tr>
                </thead>
                <tbody>
                  {paymentRows.length === 0 ? (
                    <tr>
                      <td colSpan={9} className="px-4 py-8 text-center text-muted-foreground">No payment data available yet.</td>
                    </tr>
                  ) : (
                    paymentRows.map(p => (
                      <tr key={p.id} className="border-b border-border/50 last:border-0 hover:bg-secondary/30">
                        <td className="px-4 py-3 font-medium">{p.customer}</td>
                        <td className="px-4 py-3 text-muted-foreground">{p.business}</td>
                        <td className="px-4 py-3">{p.plan}</td>
                        <td className="px-4 py-3 tabular-nums">{p.amount}</td>
                        <td className="px-4 py-3"><StatusBadge tone="bloom">{p.provider}</StatusBadge></td>
                        <td className="px-4 py-3 text-muted-foreground">{p.offer}</td>
                        <td className="px-4 py-3"><StatusBadge tone={p.status.toLowerCase() as any}>{p.status}</StatusBadge></td>
                        <td className="px-4 py-3 text-muted-foreground">{p.date}</td>
                        <td className="px-4 py-3 text-muted-foreground">{p.next}</td>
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

function Stat({ l, v }: { l: string; v: string }) {
  return (
    <div className="card-soft p-5">
      <div className="text-xs uppercase tracking-wider text-muted-foreground">{l}</div>
      <div className="font-serif text-3xl mt-2 tabular-nums">{v}</div>
    </div>
  );
}
