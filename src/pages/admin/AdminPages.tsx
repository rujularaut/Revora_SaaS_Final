import { useEffect, useState } from "react";
import { PageHeader, StatCard, EmptyState } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { Inbox, Tag, Plus, Bot, MessageSquare, ShieldCheck, AlertTriangle, Loader2, Trash2, X } from "lucide-react";
import { apiClient } from "@/lib/api";

// 1. AdminBusinesses Component
export function AdminBusinesses() {
  const [businesses, setBusinesses] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function load() {
      try {
        const res = await apiClient<any[]>("/admin/businesses");
        setBusinesses(res);
      } catch (err) {
        console.error("Failed to load businesses:", err);
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  return (
    <>
      <PageHeader title="Businesses" subtitle="Every business connected to TickReply." />
      <div className="card-soft overflow-hidden">
        {loading ? (
          <div className="flex items-center justify-center p-12 text-muted-foreground">
            <Loader2 className="size-6 animate-spin mr-2" /> Loading businesses...
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-[11px] uppercase tracking-wider text-muted-foreground bg-secondary/40">
                <tr>
                  {["Business", "User", "Category", "City", "Locations", "Rating", "Reviews", "Pending", "Negative"].map(h => (
                    <th key={h} className="text-left px-4 py-3 font-bold">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {businesses.length === 0 ? (
                  <tr>
                    <td colSpan={9} className="px-4 py-8 text-center text-muted-foreground">
                      No businesses registered yet.
                    </td>
                  </tr>
                ) : (
                  businesses.map(b => (
                    <tr key={b.id} className="border-b border-border/50 last:border-0">
                      <td className="px-4 py-3 font-medium">{b.name}</td>
                      <td className="px-4 py-3 text-muted-foreground">{b.user}</td>
                      <td className="px-4 py-3"><StatusBadge tone="bloom">{b.category}</StatusBadge></td>
                      <td className="px-4 py-3">{b.city}</td>
                      <td className="px-4 py-3 tabular-nums">{b.locations_count}</td>
                      <td className="px-4 py-3 tabular-nums">{b.rating.toFixed(1)}</td>
                      <td className="px-4 py-3 tabular-nums">{b.total_reviews}</td>
                      <td className="px-4 py-3 tabular-nums">{b.pending_replies}</td>
                      <td className="px-4 py-3 tabular-nums text-destructive">{b.negative_reviews}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </>
  );
}

// 2. AdminLocations Component
export function AdminLocations() {
  const [locations, setLocations] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function load() {
      try {
        const res = await apiClient<any[]>("/admin/locations");
        setLocations(res);
      } catch (err) {
        console.error("Failed to load locations:", err);
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  return (
    <>
      <PageHeader title="Locations" subtitle="All connected outlets across all businesses." />
      <div className="card-soft overflow-hidden">
        {loading ? (
          <div className="flex items-center justify-center p-12 text-muted-foreground">
            <Loader2 className="size-6 animate-spin mr-2" /> Loading locations...
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-[11px] uppercase tracking-wider text-muted-foreground bg-secondary/40">
                <tr>
                  {["Business", "Location", "City", "Reviews", "Replies", "Pending", "Negative", "Auto-replies", "Status"].map(h => (
                    <th key={h} className="text-left px-4 py-3 font-bold">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {locations.length === 0 ? (
                  <tr>
                    <td colSpan={9} className="px-4 py-8 text-center text-muted-foreground">
                      No locations found.
                    </td>
                  </tr>
                ) : (
                  locations.map(l => (
                    <tr key={l.id} className="border-b border-border/50 last:border-0">
                      <td className="px-4 py-3 font-medium">{l.business_name}</td>
                      <td className="px-4 py-3">{l.location_name}</td>
                      <td className="px-4 py-3">{l.city}</td>
                      <td className="px-4 py-3 tabular-nums">{l.total_reviews}</td>
                      <td className="px-4 py-3 tabular-nums">{l.replies_posted}</td>
                      <td className="px-4 py-3 tabular-nums">{l.pending_replies}</td>
                      <td className="px-4 py-3 tabular-nums text-destructive">{l.negative_reviews}</td>
                      <td className="px-4 py-3 tabular-nums">{l.auto_replies}</td>
                      <td className="px-4 py-3">
                        <StatusBadge tone={l.status === "Connected" ? "connected" : l.status === "Sync Failed" ? "syncfailed" : "reconnect"}>
                          {l.status}
                        </StatusBadge>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </>
  );
}

// 3. AdminReviewsMonitor Component
export function AdminReviewsMonitor() {
  const [reviews, setReviews] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function load() {
      try {
        const res = await apiClient<any[]>("/admin/reviews");
        setReviews(res);
      } catch (err) {
        console.error("Failed to load reviews:", err);
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  return (
    <>
      <PageHeader title="Reviews monitor" subtitle="Every review across the platform." />
      <div className="card-soft overflow-hidden">
        {loading ? (
          <div className="flex items-center justify-center p-12 text-muted-foreground">
            <Loader2 className="size-6 animate-spin mr-2" /> Loading platform reviews...
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-[11px] uppercase tracking-wider text-muted-foreground bg-secondary/40">
                <tr>
                  {["Location", "Author", "Rating", "Review", "User action", "Reply status", "Date"].map(h => (
                    <th key={h} className="text-left px-4 py-3 font-bold">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {reviews.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="px-4 py-8 text-center text-muted-foreground">
                      No reviews logged yet.
                    </td>
                  </tr>
                ) : (
                  reviews.map(r => (
                    <tr key={r.id} className="border-b border-border/50 last:border-0">
                      <td className="px-4 py-3 font-medium text-foreground">{r.location}</td>
                      <td className="px-4 py-3 text-muted-foreground">{r.author}</td>
                      <td className="px-4 py-3 tabular-nums font-semibold">{r.rating}★</td>
                      <td className="px-4 py-3 max-w-md truncate">{r.text || <em className="text-muted-foreground">No text</em>}</td>
                      <td className="px-4 py-3">
                        <StatusBadge tone={r.userAction === "YES" ? "active" : r.userAction === "SKIP" ? "skipped" : "pending"}>
                          {r.userAction}
                        </StatusBadge>
                      </td>
                      <td className="px-4 py-3"><StatusBadge tone={r.replyStatus.toLowerCase() as any}>{r.replyStatus}</StatusBadge></td>
                      <td className="px-4 py-3 text-muted-foreground">{r.date}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </>
  );
}

// 4. AdminSubscriptions Component
export function AdminSubscriptions() {
  return (
    <>
      <PageHeader title="Subscriptions" subtitle="Recurring subscription health and churn." />
      <div className="grid sm:grid-cols-4 gap-4 mb-6">
        <StatCard label="Active" value="1" trend="+100%" />
        <StatCard label="Trial" value="0" />
        <StatCard label="Cancelled" value="0" hint="last 30d" />
        <StatCard label="Churn" value="0.0%" trend="0.0%" />
      </div>
      <EmptyState icon={Inbox} title="Detailed subscription log" message="Per-customer subscription history will appear here as users upgrade." />
    </>
  );
}

// 5. AdminCoupons Component
export function AdminCoupons() {
  const [coupons, setCoupons] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [showModal, setShowModal] = useState(false);
  const [code, setCode] = useState("");
  const [discountText, setDiscountText] = useState("");
  const [discountPercent, setDiscountPercent] = useState(20);
  const [validTill, setValidTill] = useState("31 Dec 2026");
  const [saving, setSaving] = useState(false);

  async function loadCoupons() {
    try {
      const res = await apiClient<any[]>("/admin/coupons");
      setCoupons(res);
    } catch (err) {
      console.error("Failed to load coupons:", err);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadCoupons();
  }, []);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    if (!code.trim() || !discountText.trim()) return;
    setSaving(true);
    try {
      await apiClient("/admin/coupons", {
        method: "POST",
        data: {
          code: code.toUpperCase().trim(),
          discount_text: discountText.trim(),
          discount_percent: discountPercent,
          valid_till: validTill,
          is_active: true,
        },
      });
      setCode("");
      setDiscountText("");
      setShowModal(false);
      await loadCoupons();
    } catch (err) {
      console.error("Failed to create coupon:", err);
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(id: string) {
    try {
      await apiClient(`/admin/coupons/${id}`, { method: "DELETE" });
      await loadCoupons();
    } catch (err) {
      console.error("Failed to delete coupon:", err);
    }
  }

  return (
    <>
      <PageHeader
        title="Offers & Coupons"
        subtitle="Promotional discount codes for new business onboarding."
        actions={
          <button
            onClick={() => setShowModal(true)}
            className="rounded-full bg-primary text-primary-foreground px-4 py-2 text-sm font-medium inline-flex items-center gap-2 hover:opacity-90 transition-opacity"
          >
            <Plus className="size-3.5" /> New coupon
          </button>
        }
      />

      <div className="grid sm:grid-cols-4 gap-4 mb-6">
        <StatCard label="Active codes" value={coupons.filter(c => c.is_active).length.toString()} />
        <StatCard label="Most used" value={coupons[0]?.code || "WELCOME50"} />
        <StatCard label="Discount given" value="₹84,200" hint="lifetime" />
        <StatCard label="Conversion" value="42%" trend="+6%" />
      </div>

      {loading ? (
        <div className="flex items-center justify-center p-12 text-muted-foreground">
          <Loader2 className="size-6 animate-spin mr-2" /> Loading coupons...
        </div>
      ) : (
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {coupons.map(o => (
            <div key={o.id || o.code} className="card-soft p-5 relative group">
              <div className="flex items-center justify-between">
                <Tag className="size-5 text-bloom" />
                <button
                  onClick={() => handleDelete(o.id)}
                  className="opacity-0 group-hover:opacity-100 p-1.5 text-muted-foreground hover:text-destructive transition-all rounded"
                  title="Delete coupon"
                >
                  <Trash2 className="size-4" />
                </button>
              </div>
              <div className="font-mono mt-3 font-bold text-lg">{o.code}</div>
              <div className="text-sm mt-1">{o.discount_text || `${o.discount_percent}% off`}</div>
              <div className="text-xs text-muted-foreground mt-2">Valid till {o.valid_till} · Used {o.uses_count || 0} times</div>
              <StatusBadge tone="active" className="mt-3">Active</StatusBadge>
            </div>
          ))}
        </div>
      )}

      {/* Modal */}
      {showModal && (
        <div className="fixed inset-0 z-50 bg-background/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="card-soft p-6 w-full max-w-md bg-card border border-border shadow-2xl rounded-2xl relative">
            <button onClick={() => setShowModal(false)} className="absolute top-4 right-4 text-muted-foreground hover:text-foreground">
              <X className="size-5" />
            </button>
            <h3 className="font-serif text-xl mb-4">Create New Coupon</h3>
            <form onSubmit={handleCreate} className="space-y-4">
              <div>
                <label className="text-xs font-semibold text-muted-foreground uppercase">Coupon Code</label>
                <input
                  type="text"
                  placeholder="e.g. FLASH30"
                  value={code}
                  onChange={e => setCode(e.target.value)}
                  className="w-full mt-1.5 px-3.5 py-2.5 rounded-xl bg-secondary/50 border border-border text-sm uppercase font-mono font-bold"
                  required
                />
              </div>
              <div>
                <label className="text-xs font-semibold text-muted-foreground uppercase">Discount Description</label>
                <input
                  type="text"
                  placeholder="e.g. 30% off for 3 months"
                  value={discountText}
                  onChange={e => setDiscountText(e.target.value)}
                  className="w-full mt-1.5 px-3.5 py-2.5 rounded-xl bg-secondary/50 border border-border text-sm"
                  required
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="text-xs font-semibold text-muted-foreground uppercase">Discount %</label>
                  <input
                    type="number"
                    min="1"
                    max="100"
                    value={discountPercent}
                    onChange={e => setDiscountPercent(Number(e.target.value))}
                    className="w-full mt-1.5 px-3.5 py-2.5 rounded-xl bg-secondary/50 border border-border text-sm"
                  />
                </div>
                <div>
                  <label className="text-xs font-semibold text-muted-foreground uppercase">Valid Till</label>
                  <input
                    type="text"
                    value={validTill}
                    onChange={e => setValidTill(e.target.value)}
                    className="w-full mt-1.5 px-3.5 py-2.5 rounded-xl bg-secondary/50 border border-border text-sm"
                  />
                </div>
              </div>
              <div className="flex justify-end gap-2.5 pt-2">
                <button
                  type="button"
                  onClick={() => setShowModal(false)}
                  className="px-4 py-2 text-sm rounded-full border border-border hover:bg-secondary"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  className="px-5 py-2 text-sm rounded-full bg-primary text-primary-foreground font-medium flex items-center gap-2"
                >
                  {saving && <Loader2 className="size-4 animate-spin" />} Save coupon
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </>
  );
}

// 6. AdminPlans Component
export function AdminPlans() {
  const [plans, setPlans] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function load() {
      try {
        const res = await apiClient<any[]>("/admin/plans");
        setPlans(res);
      } catch (err) {
        console.error("Failed to load plans:", err);
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  return (
    <>
      <PageHeader title="Plans" subtitle="Pricing tiers and subscriber entitlements." />
      {loading ? (
        <div className="flex items-center justify-center p-12 text-muted-foreground">
          <Loader2 className="size-6 animate-spin mr-2" /> Loading plans...
        </div>
      ) : (
        <div className="grid md:grid-cols-3 gap-4">
          {plans.map(p => (
            <div key={p.id || p.name} className="card-soft p-6">
              <h3 className="font-serif text-2xl">{p.name}</h3>
              <div className="mt-3 text-sm text-muted-foreground">
                ₹{p.price_inr?.toLocaleString()}/mo · ${p.price_usd}/mo
              </div>
              <ul className="mt-4 text-sm space-y-1.5 text-foreground/80">
                <li>{p.locations_limit} {p.locations_limit === 1 ? "location" : "locations"} limit</li>
                <li>{p.reviews_limit?.toLocaleString()} reviews/mo</li>
                {(p.features || []).map((f: string) => <li key={f}>✓ {f}</li>)}
              </ul>
              <StatusBadge tone="active" className="mt-4">Active</StatusBadge>
            </div>
          ))}
        </div>
      )}
    </>
  );
}

// 7. AdminAIUsage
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
      <EmptyState icon={Bot} title="Detailed token charts" message="Tone usage and cost-over-time charts will appear here." />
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
        <div className="card-soft overflow-hidden">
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
      <PageHeader title="Reports" subtitle="Schedule and download platform reports." />
      <EmptyState icon={Inbox} title="No reports generated yet" message="Set up weekly or monthly automated digests for your team." action={<button className="rounded-full bg-primary text-primary-foreground px-5 py-2.5 text-sm font-medium">Generate first report</button>} />
    </>
  );
}

// 11. AdminSupport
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

// 12. AdminSettings
export function AdminSettings() {
  return (
    <>
      <PageHeader title="Settings" subtitle="Platform configuration and team access." />
      <EmptyState icon={Inbox} title="Admin settings" message="Manage staff roles, API keys, billing accounts and audit logs." />
    </>
  );
}
