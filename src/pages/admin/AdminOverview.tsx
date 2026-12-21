import { PageHeader, StatCard } from "@/components/dashboard/StatCard";
import { StatusBadge, autoTone } from "@/components/dashboard/StatusBadge";
import { LoadState } from "@/components/dashboard/LoadState";
import { Users, IndianRupee } from "lucide-react";
import { formatMetric, formatRupees, UNAVAILABLE } from "@/lib/metrics";
import { TEST_MODE, type AdminOverviewData } from "@/lib/admin";
import { useLoad } from "@/hooks/use-load";

export default function AdminOverview() {
  const load = useLoad<AdminOverviewData>("/admin/overview");

  return (
    <>
      <PageHeader title="Founder console" subtitle="Figures from the database. What is not recorded is shown as not available." />
      <LoadState load={load} loading="Loading founder console...">
        {(data) => (
          <>
            <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
              <StatCard label="Total users" value={data.total_users} hint="including administrators" icon={Users} />
              <StatCard label="Paid users" value={formatMetric(data.paid_users)} hint={data.paid_users === null ? UNAVAILABLE : "verified payment, plan running"} />
              <StatCard label="Trial users" value={data.trial_users} hint="trial running" />
              <StatCard label="Ended" value={data.ended_users} hint="trial or paid plan ran out" />
              <StatCard label="Businesses" value={data.total_businesses} />
              <StatCard label="Locations" value={data.total_locations} />
              <StatCard label="Reviews / mo" value={formatMetric(data.reviews_per_month)} hint={data.reviews_per_month === null ? UNAVAILABLE : "last 30 days"} />
              <StatCard label="Replies posted / mo" value={data.replies_per_month} hint="confirmed by Google, last 30 days" />
              <StatCard label="Revenue, 30 days" value={formatRupees(data.revenue_30_days_inr)} hint={data.revenue_30_days_inr === null ? UNAVAILABLE : "verified payments"} icon={IndianRupee} />
              <StatCard label="Revenue, total" value={formatRupees(data.revenue_total_inr)} hint={data.revenue_total_inr === null ? UNAVAILABLE : "verified payments"} />
              <StatCard label="Net profit" value="—" hint={UNAVAILABLE} />
            </div>
            <p className="text-xs text-muted-foreground mt-4 mb-6">
              {data.payments_live
                ? "Revenue is what customers paid through Razorpay and did not get back, before fees and taxes. Costs are not recorded, so there is no profit."
                : `${TEST_MODE} Costs are not recorded, so there is no profit.`}
            </p>

            <div className="card-soft overflow-hidden">
              <div className="px-5 py-4 border-b border-border"><h3 className="font-serif text-xl">Recent signups</h3></div>
              {data.recent_signups.length === 0 ? (
                <div className="p-6 text-center text-sm text-muted-foreground">No signups yet.</div>
              ) : (
                data.recent_signups.slice(0, 5).map((u) => (
                  <div key={u.id} className="px-5 py-3 border-b border-border/50 last:border-0 flex justify-between items-center gap-3 text-sm">
                    <div className="min-w-0">
                      <div className="font-medium truncate">{u.name}</div>
                      <div className="text-xs text-muted-foreground truncate">{u.email} {u.business_name ? `· ${u.business_name}` : ""}</div>
                    </div>
                    <StatusBadge tone={autoTone(u.status)}>{u.status}</StatusBadge>
                  </div>
                ))
              )}
            </div>
          </>
        )}
      </LoadState>
    </>
  );
}
