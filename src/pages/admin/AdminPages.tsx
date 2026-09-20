import { useState } from "react";
import { PageHeader, StatCard, EmptyState } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { Inbox, Tag, Plus, Bot, MessageSquare, ShieldCheck, AlertTriangle, Building2, MapPin, Package } from "lucide-react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { api, ApiPlan, ApiCoupon, ApiBusiness } from "@/lib/api";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";

// ── Admin Businesses ──────────────────────────────────────────
export function AdminBusinesses() {
  const { data: businesses = [] } = useQuery({
    queryKey: ["admin-businesses"],
    queryFn: api.getAdminBusinesses,
    refetchInterval: 5000,
  });

  return (
    <>
      <PageHeader title="Businesses" subtitle="Every business connected to Revora." />
      {businesses.length === 0 ? (
        <EmptyState
          icon={Building2}
          title="No businesses found"
          message="Businesses registered by users will appear here."
        />
      ) : (
        <div className="card-soft overflow-hidden">
          <table className="w-full text-sm">
            <thead className="text-[11px] uppercase tracking-wider text-muted-foreground bg-secondary/40">
              <tr>
                {["Business", "Owner Email", "Locations", "Plan", "Status", "Registered"].map(h => (
                  <th key={h} className="text-left px-4 py-3 font-bold">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {businesses.map((b: ApiBusiness) => (
                <tr key={b.id} className="border-b border-border/50 last:border-0">
                  <td className="px-4 py-3 font-medium">{b.name}</td>
                  <td className="px-4 py-3 text-muted-foreground">{b.owner_email}</td>
                  <td className="px-4 py-3 tabular-nums">{b.location_count}</td>
                  <td className="px-4 py-3">
                    <StatusBadge tone="bloom">{b.subscription_plan || "None"}</StatusBadge>
                  </td>
                  <td className="px-4 py-3">
                    <StatusBadge tone={b.is_active ? "active" : "failed"}>
                      {b.is_active ? "Active" : "Inactive"}
                    </StatusBadge>
                  </td>
                  <td className="px-4 py-3 text-muted-foreground">
                    {new Date(b.created_at).toLocaleDateString()}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

// ── Admin Locations ───────────────────────────────────────────
export function AdminLocations() {
  return (
    <>
      <PageHeader title="Locations" subtitle="All connected outlets across all businesses." />
      <EmptyState
        icon={MapPin}
        title="No locations connected"
        message="Locations will appear here when business owners link their Google Business Profile."
      />
    </>
  );
}

// ── Admin Reviews Monitor ─────────────────────────────────────
export function AdminReviewsMonitor() {
  return (
    <>
      <PageHeader title="Reviews monitor" subtitle="Every review across the platform." />
      <EmptyState
        icon={Inbox}
        title="No reviews recorded"
        message="Synced reviews from Google Business Profile will appear here."
      />
    </>
  );
}

// ── Admin Subscriptions ───────────────────────────────────────
export function AdminSubscriptions() {
  return (
    <>
      <PageHeader title="Subscriptions" subtitle="Recurring subscription health and churn." />
      <div className="grid sm:grid-cols-4 gap-4 mb-6">
        <StatCard label="Active" value="0" />
        <StatCard label="Trial" value="0" />
        <StatCard label="Cancelled" value="0" />
        <StatCard label="Churn" value="0%" />
      </div>
      <EmptyState
        icon={Inbox}
        title="No active subscriptions"
        message="Per-customer subscription history will appear here once users subscribe."
      />
    </>
  );
}

// ── Admin Coupons ─────────────────────────────────────────────
export function AdminCoupons() {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [code, setCode] = useState("");
  const [discount, setDiscount] = useState(20);
  const [maxUses, setMaxUses] = useState(100);

  const { data: coupons = [] } = useQuery({
    queryKey: ["admin-coupons"],
    queryFn: api.getAdminCoupons,
    refetchInterval: 5000,
  });

  const createMutation = useMutation({
    mutationFn: api.createCoupon,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin-coupons"] });
      setOpen(false);
      setCode("");
    },
  });

  return (
    <>
      <PageHeader
        title="Offers & Coupons"
        subtitle="Promotional codes and their performance."
        actions={
          <button
            onClick={() => setOpen(true)}
            className="rounded-full bg-primary text-primary-foreground px-4 py-2 text-sm font-medium inline-flex items-center gap-2"
          >
            <Plus className="size-3.5" /> New coupon
          </button>
        }
      />
      <div className="grid sm:grid-cols-4 gap-4 mb-6">
        <StatCard label="Active codes" value={coupons.filter(c => c.is_active).length} />
        <StatCard label="Total created" value={coupons.length} />
        <StatCard label="Total redemptions" value={coupons.reduce((acc, c) => acc + c.current_uses, 0)} />
        <StatCard label="Conversion" value="0%" />
      </div>

      {coupons.length === 0 ? (
        <EmptyState
          icon={Tag}
          title="No coupons created"
          message="Create promotional coupon codes to offer discounts to customers."
          action={
            <button
              onClick={() => setOpen(true)}
              className="rounded-full bg-primary text-primary-foreground px-5 py-2.5 text-sm font-medium"
            >
              Create first coupon
            </button>
          }
        />
      ) : (
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {coupons.map((c: ApiCoupon) => (
            <div key={c.id} className="card-soft p-5">
              <Tag className="size-5 text-bloom" />
              <div className="font-mono mt-3 font-bold">{c.code}</div>
              <div className="text-sm mt-1">{c.discount_percentage}% off</div>
              <div className="text-xs text-muted-foreground mt-2">
                Uses: {c.current_uses} / {c.max_uses}
              </div>
              <StatusBadge tone={c.is_active ? "active" : "failed"} className="mt-3">
                {c.is_active ? "Active" : "Inactive"}
              </StatusBadge>
            </div>
          ))}
        </div>
      )}

      {/* Create Coupon Modal */}
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Create New Coupon</DialogTitle>
          </DialogHeader>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              createMutation.mutate({
                code,
                discount_percentage: Number(discount),
                max_uses: Number(maxUses),
              });
            }}
            className="space-y-4"
          >
            <div>
              <label className="text-xs font-semibold text-muted-foreground uppercase">Code</label>
              <input
                type="text"
                required
                value={code}
                onChange={e => setCode(e.target.value.toUpperCase())}
                placeholder="e.g. SUMMER50"
                className="w-full mt-1 border rounded-lg px-3 py-2 text-sm bg-background"
              />
            </div>
            <div>
              <label className="text-xs font-semibold text-muted-foreground uppercase">Discount (%)</label>
              <input
                type="number"
                min="1"
                max="100"
                required
                value={discount}
                onChange={e => setDiscount(Number(e.target.value))}
                className="w-full mt-1 border rounded-lg px-3 py-2 text-sm bg-background"
              />
            </div>
            <div>
              <label className="text-xs font-semibold text-muted-foreground uppercase">Max Uses</label>
              <input
                type="number"
                min="1"
                required
                value={maxUses}
                onChange={e => setMaxUses(Number(e.target.value))}
                className="w-full mt-1 border rounded-lg px-3 py-2 text-sm bg-background"
              />
            </div>
            <DialogFooter>
              <button
                type="submit"
                disabled={createMutation.isPending}
                className="rounded-full bg-primary text-primary-foreground px-5 py-2 text-sm font-medium"
              >
                {createMutation.isPending ? "Saving..." : "Save Coupon"}
              </button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </>
  );
}

// ── Admin AI Usage ────────────────────────────────────────────
export function AdminAIUsage() {
  return (
    <>
      <PageHeader title="AI Usage" subtitle="Gemini consumption and cost trends." />
      <div className="grid sm:grid-cols-4 gap-4 mb-6">
        <StatCard label="Replies generated" value="0" icon={Bot} />
        <StatCard label="Avg tokens / reply" value="0" />
        <StatCard label="Edited by users" value="0%" />
        <StatCard label="Estimated cost" value="₹0" />
      </div>
      <EmptyState
        icon={Bot}
        title="No AI activity recorded"
        message="Gemini token metrics and cost-over-time will plot here once reviews start getting processed."
      />
    </>
  );
}

// ── Admin WhatsApp Logs ───────────────────────────────────────
export function AdminWhatsAppLogs() {
  return (
    <>
      <PageHeader title="WhatsApp Logs" subtitle="Delivery and approval events." />
      <div className="grid sm:grid-cols-4 gap-4 mb-6">
        <StatCard label="Sent" value="0" icon={MessageSquare} />
        <StatCard label="Delivered" value="0%" />
        <StatCard label="YES clicks" value="0" />
        <StatCard label="WA cost" value="₹0" />
      </div>
      <EmptyState
        icon={MessageSquare}
        title="No WhatsApp events"
        message="Twilio WhatsApp messages and approval callbacks will appear here."
      />
    </>
  );
}

// ── Admin Google Health ───────────────────────────────────────
export function AdminGoogleHealth() {
  return (
    <>
      <PageHeader title="Google Sync Health" subtitle="Token freshness and reply post success." />
      <div className="grid sm:grid-cols-4 gap-4 mb-6">
        <StatCard label="Healthy" value="0" icon={ShieldCheck} />
        <StatCard label="Expired tokens" value="0" />
        <StatCard label="Failed syncs" value="0" icon={AlertTriangle} />
        <StatCard label="Reply success" value="0%" />
      </div>
      <EmptyState
        icon={ShieldCheck}
        title="No Google connections"
        message="Connected Google Business Profile health logs will appear here."
      />
    </>
  );
}

// ── Admin Plans ───────────────────────────────────────────────
export function AdminPlans() {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [priceInr, setPriceInr] = useState(299);
  const [reviewLimit, setReviewLimit] = useState(50);

  const { data: plans = [] } = useQuery({
    queryKey: ["admin-plans"],
    queryFn: api.getPlans,
    refetchInterval: 5000,
  });

  const createMutation = useMutation({
    mutationFn: api.createPlan,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin-plans"] });
      setOpen(false);
      setName("");
    },
  });

  return (
    <>
      <PageHeader
        title="Plans"
        subtitle="Pricing and entitlements."
        actions={
          <button
            onClick={() => setOpen(true)}
            className="rounded-full bg-primary text-primary-foreground px-4 py-2 text-sm font-medium inline-flex items-center gap-2"
          >
            <Plus className="size-3.5" /> New plan
          </button>
        }
      />

      {plans.length === 0 ? (
        <EmptyState
          icon={Package}
          title="No subscription plans"
          message="Create your first pricing plan to start monetizing."
          action={
            <button
              onClick={() => setOpen(true)}
              className="rounded-full bg-primary text-primary-foreground px-5 py-2.5 text-sm font-medium"
            >
              Create first plan
            </button>
          }
        />
      ) : (
        <div className="grid md:grid-cols-3 gap-4">
          {plans.map((p: ApiPlan) => (
            <div key={p.id} className="card-soft p-6">
              <h3 className="font-serif text-2xl">{p.name}</h3>
              <div className="mt-3 text-sm text-muted-foreground font-semibold">
                ₹{(p.price_inr / 100).toLocaleString()}/month
              </div>
              <ul className="mt-4 text-sm space-y-1.5 text-foreground/80">
                <li>Limit: {p.review_limit} reviews/month</li>
                <li>AI review replies: Included</li>
                <li>WhatsApp approvals: Included</li>
              </ul>
              <StatusBadge tone={p.is_active ? "active" : "failed"} className="mt-4">
                {p.is_active ? "Active" : "Inactive"}
              </StatusBadge>
            </div>
          ))}
        </div>
      )}

      {/* Create Plan Modal */}
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Create Subscription Plan</DialogTitle>
          </DialogHeader>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              createMutation.mutate({
                name,
                price_inr: Math.round(priceInr * 100), // convert rupees to paise
                review_limit: Number(reviewLimit),
              });
            }}
            className="space-y-4"
          >
            <div>
              <label className="text-xs font-semibold text-muted-foreground uppercase">Plan Name</label>
              <input
                type="text"
                required
                value={name}
                onChange={e => setName(e.target.value)}
                placeholder="e.g. Starter"
                className="w-full mt-1 border rounded-lg px-3 py-2 text-sm bg-background"
              />
            </div>
            <div>
              <label className="text-xs font-semibold text-muted-foreground uppercase">Price (₹ INR / mo)</label>
              <input
                type="number"
                min="1"
                required
                value={priceInr}
                onChange={e => setPriceInr(Number(e.target.value))}
                className="w-full mt-1 border rounded-lg px-3 py-2 text-sm bg-background"
              />
            </div>
            <div>
              <label className="text-xs font-semibold text-muted-foreground uppercase">Monthly Review Limit</label>
              <input
                type="number"
                min="1"
                required
                value={reviewLimit}
                onChange={e => setReviewLimit(Number(e.target.value))}
                className="w-full mt-1 border rounded-lg px-3 py-2 text-sm bg-background"
              />
            </div>
            <DialogFooter>
              <button
                type="submit"
                disabled={createMutation.isPending}
                className="rounded-full bg-primary text-primary-foreground px-5 py-2 text-sm font-medium"
              >
                {createMutation.isPending ? "Saving..." : "Save Plan"}
              </button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </>
  );
}

// ── Admin Reports ─────────────────────────────────────────────
export function AdminReports() {
  return (
    <>
      <PageHeader title="Reports" subtitle="Schedule and download platform reports." />
      <EmptyState
        icon={Inbox}
        title="No reports generated yet"
        message="Set up weekly or monthly automated digests for your team."
        action={
          <button className="rounded-full bg-primary text-primary-foreground px-5 py-2.5 text-sm font-medium">
            Generate first report
          </button>
        }
      />
    </>
  );
}

// ── Admin Support ─────────────────────────────────────────────
export function AdminSupport() {
  return (
    <>
      <PageHeader title="Support" subtitle="Tickets, failed jobs and manual intervention." />
      <div className="grid sm:grid-cols-4 gap-4 mb-6">
        <StatCard label="Open tickets" value="0" />
        <StatCard label="Failed payments" value="0" />
        <StatCard label="Failed Google syncs" value="0" />
        <StatCard label="Failed WhatsApp" value="0" />
      </div>
      <EmptyState
        icon={Inbox}
        title="Triage center"
        message="Tickets, manual retry and resend tools will live here."
      />
    </>
  );
}

// ── Admin Settings ────────────────────────────────────────────
export function AdminSettings() {
  return (
    <>
      <PageHeader title="Settings" subtitle="Platform configuration and team access." />
      <EmptyState
        icon={Inbox}
        title="Admin settings"
        message="Manage staff roles, API keys, billing accounts and audit logs."
      />
    </>
  );
}
