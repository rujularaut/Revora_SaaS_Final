import { PageHeader, StatCard, EmptyState } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { mockReviews, mockLocations, mockOffers, mockPlans } from "@/lib/mock-data";
import { Inbox, Tag, Plus, Bot, MessageSquare, ShieldCheck, AlertTriangle } from "lucide-react";

// Generic admin pages — compact but complete

export function AdminBusinesses() {
  return (
    <>
      <PageHeader title="Businesses" subtitle="Every business connected to ReviewPilot." />
      <div className="card-soft overflow-hidden">
        <table className="w-full text-sm">
          <thead className="text-[11px] uppercase tracking-wider text-muted-foreground bg-secondary/40">
            <tr>{["Business", "Owner", "Category", "City", "Locations", "Rating", "Reviews", "Pending", "Negative"].map(h => <th key={h} className="text-left px-4 py-3 font-bold">{h}</th>)}</tr>
          </thead>
          <tbody>
            {mockLocations.map(l => (
              <tr key={l.id} className="border-b border-border/50 last:border-0">
                <td className="px-4 py-3 font-medium">{l.name.split(" — ")[0]}</td>
                <td className="px-4 py-3 text-muted-foreground">Aarav Mehta</td>
                <td className="px-4 py-3"><StatusBadge tone="bloom">Salon</StatusBadge></td>
                <td className="px-4 py-3">{l.city}</td>
                <td className="px-4 py-3 tabular-nums">1</td>
                <td className="px-4 py-3 tabular-nums">{l.rating.toFixed(1)}</td>
                <td className="px-4 py-3 tabular-nums">{l.totalReviews}</td>
                <td className="px-4 py-3 tabular-nums">{l.pendingReplies}</td>
                <td className="px-4 py-3 tabular-nums text-destructive">{l.negativeReviews}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

export function AdminLocations() {
  return (
    <>
      <PageHeader title="Locations" subtitle="All connected outlets across all businesses." />
      <div className="card-soft overflow-hidden">
        <table className="w-full text-sm">
          <thead className="text-[11px] uppercase tracking-wider text-muted-foreground bg-secondary/40">
            <tr>{["Business", "Location", "City", "Reviews/mo", "Replies", "Pending", "Negative", "Auto-replies", "Failed", "Status"].map(h => <th key={h} className="text-left px-4 py-3 font-bold">{h}</th>)}</tr>
          </thead>
          <tbody>
            {mockLocations.map(l => (
              <tr key={l.id} className="border-b border-border/50 last:border-0">
                <td className="px-4 py-3 font-medium">{l.name.split(" — ")[0]}</td>
                <td className="px-4 py-3">{l.name.split(" — ")[1]}</td>
                <td className="px-4 py-3">{l.city}</td>
                <td className="px-4 py-3 tabular-nums">{Math.floor(l.totalReviews / 8)}</td>
                <td className="px-4 py-3 tabular-nums">{Math.floor(l.totalReviews / 9)}</td>
                <td className="px-4 py-3 tabular-nums">{l.pendingReplies}</td>
                <td className="px-4 py-3 tabular-nums text-destructive">{l.negativeReviews}</td>
                <td className="px-4 py-3 tabular-nums">{Math.floor(l.totalReviews / 14)}</td>
                <td className="px-4 py-3 tabular-nums">2</td>
                <td className="px-4 py-3"><StatusBadge tone={l.status === "Connected" ? "connected" : l.status === "Sync Failed" ? "syncfailed" : "reconnect"}>{l.status}</StatusBadge></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

export function AdminReviewsMonitor() {
  return (
    <>
      <PageHeader title="Reviews monitor" subtitle="Every review across the platform." />
      <div className="card-soft overflow-hidden">
        <table className="w-full text-sm">
          <thead className="text-[11px] uppercase tracking-wider text-muted-foreground bg-secondary/40">
            <tr>{["Business", "Rating", "Review", "Owner action", "Reply status", "Date"].map(h => <th key={h} className="text-left px-4 py-3 font-bold">{h}</th>)}</tr>
          </thead>
          <tbody>
            {mockReviews.map(r => (
              <tr key={r.id} className="border-b border-border/50 last:border-0">
                <td className="px-4 py-3 text-muted-foreground">{r.location}</td>
                <td className="px-4 py-3 tabular-nums">{r.rating}★</td>
                <td className="px-4 py-3 max-w-md truncate">{r.text || <em className="text-muted-foreground">No text</em>}</td>
                <td className="px-4 py-3"><StatusBadge tone={r.ownerAction === "YES" ? "active" : r.ownerAction === "SKIP" ? "skipped" : "pending"}>{r.ownerAction}</StatusBadge></td>
                <td className="px-4 py-3"><StatusBadge tone={r.replyStatus.toLowerCase() as any}>{r.replyStatus}</StatusBadge></td>
                <td className="px-4 py-3 text-muted-foreground">{r.date}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

export function AdminSubscriptions() {
  return (
    <>
      <PageHeader title="Subscriptions" subtitle="Recurring subscription health and churn." />
      <div className="grid sm:grid-cols-4 gap-4 mb-6">
        <StatCard label="Active" value="438" trend="+24" />
        <StatCard label="Trial" value="86" />
        <StatCard label="Cancelled" value="38" hint="last 30d" />
        <StatCard label="Churn" value="2.1%" trend="-0.4%" />
      </div>
      <EmptyState icon={Inbox} title="Detailed subscription log" message="Per-customer subscription history will appear here." />
    </>
  );
}

export function AdminCoupons() {
  return (
    <>
      <PageHeader title="Offers & Coupons" subtitle="Promotional codes and their performance."
        actions={<button className="rounded-full bg-primary text-primary-foreground px-4 py-2 text-sm font-medium inline-flex items-center gap-2"><Plus className="size-3.5" /> New coupon</button>} />
      <div className="grid sm:grid-cols-4 gap-4 mb-6">
        <StatCard label="Active codes" value="5" />
        <StatCard label="Most used" value="WELCOME50" />
        <StatCard label="Discount given" value="₹84,200" hint="this month" />
        <StatCard label="Conversion" value="42%" trend="+6%" />
      </div>
      <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {mockOffers.map(o => (
          <div key={o.code} className="card-soft p-5">
            <Tag className="size-5 text-bloom" />
            <div className="font-mono mt-3 font-bold">{o.code}</div>
            <div className="text-sm mt-1">{o.discount}</div>
            <div className="text-xs text-muted-foreground mt-2">Valid till {o.validTill}</div>
            <StatusBadge tone="active" className="mt-3">Active</StatusBadge>
          </div>
        ))}
      </div>
    </>
  );
}

export function AdminAIUsage() {
  return (
    <>
      <PageHeader title="AI Usage" subtitle="Gemini consumption and cost trends." />
      <div className="grid sm:grid-cols-4 gap-4 mb-6">
        <StatCard label="Replies generated" value="34.1k" trend="+19%" icon={Bot} />
        <StatCard label="Avg tokens / reply" value="148" />
        <StatCard label="Edited by users" value="22%" hint="quality signal" />
        <StatCard label="Estimated cost" value="₹18,420" trend="-4%" />
      </div>
      <EmptyState icon={Bot} title="Detailed token charts" message="Tone usage, template usage, and cost-over-time charts will appear here." />
    </>
  );
}

export function AdminWhatsAppLogs() {
  return (
    <>
      <PageHeader title="WhatsApp / SMS Logs" subtitle="Delivery and approval events." />
      <div className="grid sm:grid-cols-4 gap-4 mb-6">
        <StatCard label="Sent" value="12,840" icon={MessageSquare} />
        <StatCard label="Delivered" value="98.6%" />
        <StatCard label="YES clicks" value="8,210" trend="+12%" />
        <StatCard label="WA cost" value="₹6,420" />
      </div>
      <div className="card-soft overflow-hidden">
        <table className="w-full text-sm">
          <thead className="text-[11px] uppercase tracking-wider text-muted-foreground bg-secondary/40">
            <tr>{["Customer", "Business", "Type", "Delivery", "Owner response", "Time"].map(h => <th key={h} className="text-left px-4 py-3 font-bold">{h}</th>)}</tr>
          </thead>
          <tbody>
            {[
              ["Aarav Mehta", "Glow Salon", "Approval", "Delivered", "YES", "2m ago"],
              ["Sara Iyer", "Bloom Café", "Negative alert", "Delivered", "EDIT", "14m ago"],
              ["Helen Park", "Park Hotels", "Approval", "Delivered", "Pending", "1h ago"],
              ["Rahul Shah", "Forge Gym", "Approval", "Failed", "—", "3h ago"],
            ].map((r, i) => (
              <tr key={i} className="border-b border-border/50 last:border-0">
                {r.map((c, j) => <td key={j} className="px-4 py-3">{c}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

export function AdminGoogleHealth() {
  return (
    <>
      <PageHeader title="Google Sync Health" subtitle="Token freshness and reply post success." />
      <div className="grid sm:grid-cols-4 gap-4 mb-6">
        <StatCard label="Healthy" value="478" icon={ShieldCheck} />
        <StatCard label="Expired tokens" value="14" hint="needs reconnect" />
        <StatCard label="Failed syncs" value="6" icon={AlertTriangle} />
        <StatCard label="Reply success" value="99.2%" trend="+0.3%" />
      </div>
      <EmptyState icon={ShieldCheck} title="Connection log" message="Per-business Google integration health will appear here." />
    </>
  );
}

export function AdminPlans() {
  return (
    <>
      <PageHeader title="Plans" subtitle="Pricing and entitlements." actions={<button className="rounded-full bg-primary text-primary-foreground px-4 py-2 text-sm font-medium inline-flex items-center gap-2"><Plus className="size-3.5" /> New plan</button>} />
      <div className="grid md:grid-cols-3 gap-4">
        {mockPlans.map(p => (
          <div key={p.name} className="card-soft p-6">
            <h3 className="font-serif text-2xl">{p.name}</h3>
            <div className="mt-3 text-sm text-muted-foreground">₹{p.priceINR}/mo · ${p.priceUSD}/mo</div>
            <ul className="mt-4 text-sm space-y-1.5 text-foreground/80">
              <li>{p.locations} locations</li>
              <li>{p.reviewsPerMonth} reviews/mo</li>
              {p.features.map(f => <li key={f}>{f}</li>)}
            </ul>
            <StatusBadge tone="active" className="mt-4">Active</StatusBadge>
          </div>
        ))}
      </div>
    </>
  );
}

export function AdminReports() {
  return (
    <>
      <PageHeader title="Reports" subtitle="Schedule and download platform reports." />
      <EmptyState icon={Inbox} title="No reports generated yet" message="Set up weekly or monthly automated digests for your team." action={<button className="rounded-full bg-primary text-primary-foreground px-5 py-2.5 text-sm font-medium">Generate first report</button>} />
    </>
  );
}

export function AdminSupport() {
  return (
    <>
      <PageHeader title="Support" subtitle="Tickets, failed jobs and manual intervention." />
      <div className="grid sm:grid-cols-4 gap-4 mb-6">
        <StatCard label="Open tickets" value="14" />
        <StatCard label="Failed payments" value="6" />
        <StatCard label="Failed Google syncs" value="6" />
        <StatCard label="Failed WhatsApp" value="3" />
      </div>
      <EmptyState icon={Inbox} title="Triage center" message="Tickets, manual retry and resend tools will live here." />
    </>
  );
}

export function AdminSettings() {
  return (
    <>
      <PageHeader title="Settings" subtitle="Platform configuration and team access." />
      <EmptyState icon={Inbox} title="Admin settings" message="Manage staff roles, API keys, billing accounts and audit logs." />
    </>
  );
}
