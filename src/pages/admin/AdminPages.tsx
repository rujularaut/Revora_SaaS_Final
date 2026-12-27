import { useEffect, useState } from "react";
import { PageHeader, StatCard, EmptyState } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { LoadState } from "@/components/dashboard/LoadState";
import { Inbox, Tag, Plus, Bot, MessageSquare, ShieldCheck, AlertTriangle, Loader2, Trash2, X } from "lucide-react";
import { toast } from "sonner";
import { apiClient } from "@/lib/api";
import type { ReplyStage } from "@/lib/contracts";
import { formatMetric, UNAVAILABLE, type Metric } from "@/lib/metrics";
import { REPLY_STAGES } from "@/lib/reply-stage";
import { messageOf, useLoad } from "@/hooks/use-load";
import { AdminTable } from "@/pages/admin/AdminTable";
import type { AdminOverviewData } from "@/lib/admin";
import { isCustomerPlan } from "@/lib/billing";

// 1. AdminBusinesses Component
interface BusinessRow {
  id: number;
  name: string;
  user: string;
  category: string | null;
  city: string | null;
  locations_count: number;
  rating: Metric;
  total_reviews: Metric;
  pending_replies: Metric;
  negative_reviews: Metric;
}

export function AdminBusinesses() {
  const load = useLoad<BusinessRow[]>("/admin/businesses");
  return (
    <>
      <PageHeader title="Businesses" subtitle="Every business registered with TickReply. Totals are not available when Google reviews are involved." />
      <LoadState load={load} loading="Loading businesses...">
        {(rows) => (
          <AdminTable
            rows={rows}
            rowKey={(b) => b.id}
            empty="No businesses registered yet."
            columns={[
              { head: "Business", cell: (b) => b.name, className: "font-medium" },
              { head: "User", cell: (b) => b.user, className: "text-muted-foreground" },
              { head: "Category", cell: (b) => (b.category ? <StatusBadge tone="bloom">{b.category}</StatusBadge> : "—") },
              { head: "City", cell: (b) => b.city || "—" },
              { head: "Locations", cell: (b) => b.locations_count },
              { head: "Rating", cell: (b) => formatMetric(b.rating, 1) },
              { head: "Reviews", cell: (b) => formatMetric(b.total_reviews) },
              { head: "Pending", cell: (b) => formatMetric(b.pending_replies) },
              { head: "Negative", cell: (b) => formatMetric(b.negative_reviews), className: "text-destructive" },
            ]}
          />
        )}
      </LoadState>
    </>
  );
}

// 2. AdminLocations Component
interface LocationRow {
  id: number;
  business_name: string;
  location_name: string;
  city: string;
  total_reviews: Metric;
  replies_posted: Metric;
  pending_replies: Metric;
  negative_reviews: Metric;
  auto_replies: Metric;
  status: string;
}

export function AdminLocations() {
  const load = useLoad<LocationRow[]>("/admin/locations");
  return (
    <>
      <PageHeader title="Locations" subtitle="All outlets of all businesses. Totals are not available when Google reviews are involved." />
      <LoadState load={load} loading="Loading locations...">
        {(rows) => (
          <AdminTable
            rows={rows}
            rowKey={(l) => l.id}
            empty="No locations found."
            columns={[
              { head: "Business", cell: (l) => l.business_name, className: "font-medium" },
              { head: "Location", cell: (l) => l.location_name },
              { head: "City", cell: (l) => l.city },
              { head: "Reviews", cell: (l) => formatMetric(l.total_reviews) },
              { head: "Replies posted", cell: (l) => formatMetric(l.replies_posted) },
              { head: "Pending", cell: (l) => formatMetric(l.pending_replies) },
              { head: "Negative", cell: (l) => formatMetric(l.negative_reviews), className: "text-destructive" },
              { head: "Auto-replies", cell: (l) => formatMetric(l.auto_replies) },
              {
                head: "Status",
                cell: (l) => (
                  <StatusBadge tone={l.status === "Connected" ? "connected" : l.status === "Sync Failed" ? "syncfailed" : "reconnect"}>
                    {l.status}
                  </StatusBadge>
                ),
              },
            ]}
          />
        )}
      </LoadState>
    </>
  );
}

// 3. AdminReviewsMonitor Component
interface ReviewRow {
  id: number;
  location: string;
  source: string;
  rating: number;
  replyStage: ReplyStage;
  date: string;
}

export function AdminReviewsMonitor() {
  const load = useLoad<ReviewRow[]>("/admin/reviews");
  return (
    <>
      <PageHeader title="Reviews monitor" subtitle="The latest 200 reviews and where their replies are. Names and texts are only visible to the business." />
      <LoadState load={load} loading="Loading platform reviews...">
        {(rows) => (
          <AdminTable
            rows={rows}
            rowKey={(r) => r.id}
            empty="No reviews logged yet."
            columns={[
              { head: "Location", cell: (r) => r.location, className: "font-medium" },
              { head: "Source", cell: (r) => r.source, className: "text-muted-foreground" },
              { head: "Rating", cell: (r) => `${r.rating}★`, className: "font-semibold" },
              { head: "Reply", cell: (r) => <StatusBadge tone={REPLY_STAGES[r.replyStage].tone}>{REPLY_STAGES[r.replyStage].label}</StatusBadge> },
              { head: "Date", cell: (r) => r.date, className: "text-muted-foreground whitespace-nowrap" },
            ]}
          />
        )}
      </LoadState>
    </>
  );
}

// 4. AdminSubscriptions Component
export function AdminSubscriptions() {
  const load = useLoad<AdminOverviewData>("/admin/overview");
  return (
    <>
      <PageHeader title="Subscriptions" subtitle="Which plans are running. Plans are paid once per period and do not renew automatically." />
      <LoadState load={load} loading="Loading subscriptions...">
        {(data) => (
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
            <StatCard label="Paid" value={formatMetric(data.paid_users)} hint={data.paid_users === null ? `${UNAVAILABLE}: Razorpay is not in live mode` : "verified payment, plan running"} />
            <StatCard label="Trial" value={data.trial_users} hint="trial running" />
            <StatCard label="Ended" value={data.ended_users} hint="trial or paid plan ran out" />
            <StatCard label="Churn" value="—" hint={UNAVAILABLE} />
          </div>
        )}
      </LoadState>
      <EmptyState icon={Inbox} title="No subscription history" message="Plan changes are not recorded over time, so churn and history are not available. The state of each customer is on the Users page." />
    </>
  );
}

// 6. AdminPlans Component
interface PlanRow {
  id: string;
  slug: string;
  name: string;
  price_inr: number;
  price_usd: number;
  locations_limit: number;
  reviews_limit: number;
  features: string[] | null;
  is_active: boolean;
}

export function AdminPlans({ compact = false }: { compact?: boolean } = {}) {
  const load = useLoad<PlanRow[]>("/admin/plans");
  return (
    <>
      {!compact && <PageHeader title="Plans" subtitle="Prices and limits, as the server applies them. The features are only a text." />}
      <LoadState load={load} loading="Loading plans...">
        {(plans) => (
          <>
            <p role="status" className="rounded-lg bg-muted/50 p-4 text-sm text-muted-foreground mb-4">
              Plan editing is unavailable because the backend currently exposes no plan-update endpoint.
            </p>
            {plans.filter(isCustomerPlan).length === 0 ? (
              <EmptyState icon={Inbox} title="No Growth or Pro plans" message="The backend did not return either customer plan." />
            ) : (
              <div className="grid md:grid-cols-2 gap-4">
                {plans.filter(isCustomerPlan).map((p) => (
                  <div key={p.id} className="card-soft p-6">
                    <h3 className="font-serif text-2xl">{p.name}</h3>
                    <div className="mt-3 text-sm text-muted-foreground">
                      ₹{p.price_inr.toLocaleString()}/mo · ${p.price_usd}/mo
                    </div>
                    <ul className="mt-4 text-sm space-y-1.5 text-foreground/80">
                      <li>{p.locations_limit} {p.locations_limit === 1 ? "location" : "locations"} limit</li>
                      <li>{p.reviews_limit.toLocaleString()} reviews/mo</li>
                      {(p.features || []).map((f) => <li key={f}>✓ {f}</li>)}
                    </ul>
                    <StatusBadge tone={p.is_active ? "active" : "skipped"} className="mt-4">{p.is_active ? "Active" : "Inactive"}</StatusBadge>
                  </div>
                ))}
              </div>
            )}
          </>
        )}
      </LoadState>
    </>
  );
}

// 7. AdminAIUsage
export function AdminAIUsage() {
  return (
    <>
      <PageHeader title="AI Usage" subtitle="Consumption and cost of AI." />
      <EmptyState icon={Bot} title="Not available yet" message="TickReply does not record tokens, cost or the number of generated replies, so there is nothing reliable to show." />
    </>
  );
}

// 8. AdminWhatsAppLogs
export function AdminWhatsAppLogs() {
  return (
    <>
      <PageHeader title="WhatsApp Logs" subtitle="Delivery and approval events." />
      <EmptyState icon={MessageSquare} title="Not available yet" message="TickReply does not receive delivery reports from Twilio yet, so there is nothing reliable to show." />
    </>
  );
}

// 9. AdminGoogleHealth
interface GoogleHealthRow {
  business_id: number;
  business_name: string;
  google_email: string | null;
  status: "connected" | "needs_reconnect";
  linked_locations: number;
  last_verified_at: string | null;
  refresh_token_expires_at: string | null;
}

export function AdminGoogleHealth() {
  const [rows, setRows] = useState<GoogleHealthRow[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    apiClient<GoogleHealthRow[]>("/admin/google-health")
      .then(setRows)
      .catch((err: Error) => setError(err.message));
  }, []);

  const header = <PageHeader title="Google Connection Health" subtitle="Last known state of each business's Google connection." />;
  if (!rows) {
    return (
      <>
        {header}
        {error ? (
          <EmptyState icon={AlertTriangle} title="Could not load" message={error} />
        ) : (
          <div className="flex items-center justify-center p-12 text-muted-foreground">
            <Loader2 className="size-6 animate-spin mr-2" /> Loading connections...
          </div>
        )}
      </>
    );
  }

  const broken = rows.filter((r) => r.status !== "connected").length;
  const date = (value: string | null) => (value ? new Date(value).toLocaleString() : "—");
  return (
    <>
      {header}
      <div className="grid sm:grid-cols-3 gap-4 mb-6">
        <StatCard label="Connected" value={rows.length - broken} icon={ShieldCheck} />
        <StatCard label="Needs reconnect" value={broken} icon={AlertTriangle} />
        <StatCard label="Linked locations" value={rows.reduce((sum, r) => sum + r.linked_locations, 0)} />
      </div>
      {rows.length === 0 ? (
        <EmptyState icon={ShieldCheck} title="No connections" message="No business has connected Google yet." />
      ) : (
        <div className="card-soft overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-[11px] uppercase tracking-wider text-muted-foreground bg-secondary/40">
              <tr>{["Business", "Google account", "Status", "Locations", "Last confirmed", "Reconnect by"].map((h) => <th key={h} className="text-left px-4 py-3 font-bold">{h}</th>)}</tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.business_id} className="border-b border-border/50 last:border-0">
                  <td className="px-4 py-3">{r.business_name}</td>
                  <td className="px-4 py-3">{r.google_email || "—"}</td>
                  <td className="px-4 py-3">
                    <StatusBadge tone={r.status === "connected" ? "connected" : "reconnect"}>
                      {r.status === "connected" ? "Connected" : "Needs reconnect"}
                    </StatusBadge>
                  </td>
                  <td className="px-4 py-3 tabular-nums">{r.linked_locations}</td>
                  <td className="px-4 py-3">{date(r.last_verified_at)}</td>
                  <td className="px-4 py-3">{date(r.refresh_token_expires_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

// 10. AdminReports
export function AdminReports() {
  return (
    <>
      <PageHeader title="Reports" subtitle="Platform reports." />
      <EmptyState icon={Inbox} title="Not available yet" message="TickReply cannot create or schedule reports yet." />
    </>
  );
}

// 11. AdminSupport
interface TicketRow {
  id: number;
  subject: string;
  category: string;
  description: string;
  priority: string;
  status: string;
  user_email: string | null;
  created_at: string;
}

export function AdminSupport() {
  const load = useLoad<TicketRow[]>("/admin/support-tickets");
  return (
    <>
      <PageHeader title="Support" subtitle="The latest 200 tickets. Answer them by email: replies cannot be sent from here yet." />
      <LoadState load={load} loading="Loading tickets...">
        {(tickets) => (
          <AdminTable
            rows={tickets}
            rowKey={(t) => t.id}
            empty="No tickets yet."
            columns={[
              { head: "Ticket", cell: (t) => `#${t.id}` },
              {
                head: "Subject",
                cell: (t) => (
                  <>
                    <div className="font-medium">{t.subject}</div>
                    <div className="text-xs text-muted-foreground whitespace-pre-wrap">{t.description}</div>
                  </>
                ),
                className: "min-w-64 max-w-lg break-words",
              },
              { head: "From", cell: (t) => t.user_email || "—" },
              { head: "Category", cell: (t) => t.category },
              { head: "Priority", cell: (t) => t.priority },
              { head: "Status", cell: (t) => <StatusBadge tone={t.status === "Open" ? "pending" : "neutral"}>{t.status}</StatusBadge> },
              { head: "Date", cell: (t) => new Date(t.created_at).toLocaleDateString(), className: "whitespace-nowrap" },
            ]}
          />
        )}
      </LoadState>
    </>
  );
}

// 12. AdminSettings
export function AdminSettings() {
  return (
    <>
      <PageHeader title="Settings" subtitle="Platform configuration and team access." />
      <EmptyState icon={Inbox} title="Not available yet" message="Keys and integrations are configured on the server. Nothing can be changed here yet." />
    </>
  );
}
