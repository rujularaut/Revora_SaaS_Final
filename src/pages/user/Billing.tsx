import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { PageHeader } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { CheckCircle2, Loader2, Tag, ShieldCheck, CreditCard, Sparkles, Receipt, X, ArrowUpRight } from "lucide-react";
import { apiClient } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatCurrencyPrice, getCountryByName } from "@/lib/countries";
import { toast } from "sonner";

interface PlanItem {
  id: string;
  name: string;
  slug: string;
  price_inr: number;
  price_usd: number;
  locations_limit: number;
  reviews_limit: number;
  features: string[];
  is_active: boolean;
}

interface InvoiceItem {
  id: number;
  invoice_number: string;
  plan_name: string;
  plan_slug: string;
  billing_cycle: string;
  currency: string;
  amount: number;
  discount_amount: number;
  coupon_applied?: string | null;
  payment_method: string;
  status: string;
  created_at: string;
}

export default function Billing() {
  const [searchParams] = useSearchParams();
  const initialCoupon = searchParams.get("coupon") || "";

  const { user, refreshUser } = useAuth();
  const [plans, setPlans] = useState<PlanItem[]>([]);
  const [invoices, setInvoices] = useState<InvoiceItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [billingCycle, setBillingCycle] = useState<"monthly" | "annual">("monthly");

  // Coupon state
  const [couponCode, setCouponCode] = useState(initialCoupon);
  const [appliedCoupon, setAppliedCoupon] = useState<{ code: string; discountPercent: number; text: string } | null>(null);
  const [validatingCoupon, setValidatingCoupon] = useState(false);

  // Upgrade Checkout Modal state
  const [selectedPlanForUpgrade, setSelectedPlanForUpgrade] = useState<PlanItem | null>(null);
  const [paymentMethod, setPaymentMethod] = useState("Razorpay / Card");
  const [processingPayment, setProcessingPayment] = useState(false);

  const countryConfig = getCountryByName(user?.country || "India");

  const loadData = async () => {
    try {
      setLoading(true);
      const [plansRes, invoicesRes] = await Promise.all([
        apiClient<PlanItem[]>("/plans"),
        apiClient<InvoiceItem[]>("/billing/invoices").catch(() => []),
      ]);
      setPlans(plansRes);
      setInvoices(invoicesRes);
    } catch (err) {
      console.error("Failed to load billing details:", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  // If initial coupon is present in URL, auto-validate
  useEffect(() => {
    if (initialCoupon && !appliedCoupon) {
      handleApplyCoupon(initialCoupon);
    }
  }, [initialCoupon]);

  const handleApplyCoupon = async (codeToTest?: string) => {
    const code = (codeToTest || couponCode).trim().toUpperCase();
    if (!code) {
      toast.error("Please enter a coupon code.");
      return;
    }

    setValidatingCoupon(true);
    try {
      const res = await apiClient<{ valid: boolean; code: string; discount_percent: number; discount_text: string; message: string }>("/coupons/validate", {
        method: "POST",
        data: { code, billing_cycle: billingCycle },
      });

      if (res.valid) {
        setAppliedCoupon({
          code: res.code,
          discountPercent: res.discount_percent,
          text: res.discount_text,
        });
        toast.success(res.message || `Coupon ${res.code} applied!`);
      }
    } catch (err: any) {
      toast.error(err.message || "Invalid coupon code.");
      setAppliedCoupon(null);
    } finally {
      setValidatingCoupon(false);
    }
  };

  const handleRemoveCoupon = () => {
    setAppliedCoupon(null);
    setCouponCode("");
    toast.info("Coupon removed.");
  };

  const currentPlanSlug = user?.currentPlanSlug || "starter";
  const currentPlan = plans.find((p) => p.slug === currentPlanSlug) || plans[0] || null;

  const handleCheckout = async () => {
    if (!selectedPlanForUpgrade) return;

    setProcessingPayment(true);
    try {
      const res = await apiClient<any>("/billing/subscribe", {
        method: "POST",
        data: {
          plan_slug: selectedPlanForUpgrade.slug,
          billing_cycle: billingCycle,
          coupon_code: appliedCoupon ? appliedCoupon.code : undefined,
          payment_method: paymentMethod,
        },
      });

      toast.success(res.message || "Plan updated successfully!");
      setSelectedPlanForUpgrade(null);
      await refreshUser();
      await loadData();
    } catch (err: any) {
      toast.error(err.message || "Payment failed. Please try again.");
    } finally {
      setProcessingPayment(false);
    }
  };

  return (
    <>
      <PageHeader
        title="Billing & Subscription"
        subtitle={`Manage your active plan, localized pricing for ${countryConfig.name} (${countryConfig.currencySymbol} ${countryConfig.currency}), and receipts.`}
      />

      {/* Top Stat Cards */}
      <div className="grid md:grid-cols-4 gap-4 mb-8">
        <div className="card-soft p-5">
          <div className="text-xs uppercase tracking-wider text-muted-foreground font-medium">Active Plan</div>
          <div className="mt-2 text-xl font-bold flex items-center gap-2">
            {currentPlan?.name || "Starter"}
            <span className="text-xs px-2 py-0.5 rounded-full bg-primary/10 text-primary font-normal capitalize">
              {user?.billingCycle || "Monthly"}
            </span>
          </div>
          <div className="text-xs text-muted-foreground mt-1">
            {user?.subscriptionStatus === "trial" ? "14-Day Free Trial" : "Active Subscription"}
          </div>
        </div>

        <div className="card-soft p-5">
          <div className="text-xs uppercase tracking-wider text-muted-foreground font-medium">Payment Gateway</div>
          <div className="mt-2 font-semibold flex items-center gap-1.5 text-foreground">
            <CreditCard className="size-4 text-primary" /> Razorpay / Stripe
          </div>
          <div className="text-xs text-muted-foreground mt-1">Encrypted 256-bit</div>
        </div>

        <div className="card-soft p-5">
          <div className="text-xs uppercase tracking-wider text-muted-foreground font-medium">Renewal / Expiry</div>
          <div className="mt-2 font-semibold text-foreground">
            {user?.subscriptionRenewsAt
              ? new Date(user.subscriptionRenewsAt).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" })
              : "30 Days from start"}
          </div>
          <div className="text-xs text-muted-foreground mt-1">Auto-renews safely</div>
        </div>

        <div className="card-soft p-5">
          <div className="text-xs uppercase tracking-wider text-muted-foreground font-medium">Billing Status</div>
          <div className="mt-2">
            <StatusBadge tone={user?.subscriptionStatus === "active" ? "paid" : "bloom"}>
              {user?.subscriptionStatus === "active" ? "Active (Paid)" : "Active (Trial)"}
            </StatusBadge>
          </div>
        </div>
      </div>

      {/* Billing Cycle Toggle + Coupon Input */}
      <div className="card-soft p-6 mb-8 flex flex-col md:flex-row items-center justify-between gap-6">
        <div className="flex items-center gap-3">
          <span className="text-sm font-medium">Billing Cycle:</span>
          <div className="bg-muted p-1 rounded-full flex items-center border border-border">
            <button
              onClick={() => setBillingCycle("monthly")}
              className={`px-4 py-1.5 rounded-full text-xs font-medium transition ${
                billingCycle === "monthly" ? "bg-card text-foreground shadow-sm font-semibold" : "text-muted-foreground hover:text-foreground"
              }`}
            >
              Monthly
            </button>
            <button
              onClick={() => setBillingCycle("annual")}
              className={`px-4 py-1.5 rounded-full text-xs font-medium transition flex items-center gap-1.5 ${
                billingCycle === "annual" ? "bg-primary text-primary-foreground shadow-sm font-semibold" : "text-muted-foreground hover:text-foreground"
              }`}
            >
              Annual <span className="bg-emerald-500 text-white text-[10px] px-1.5 py-0.2 rounded-full font-bold">Save 20%</span>
            </button>
          </div>
        </div>

        {/* Coupon Code Box */}
        <div className="flex items-center gap-2 w-full md:w-auto">
          {appliedCoupon ? (
            <div className="flex items-center gap-2 px-3 py-1.5 rounded-full bg-emerald-500/10 border border-emerald-500/20 text-emerald-600 text-xs">
              <Sparkles className="size-3.5" />
              <span><strong>{appliedCoupon.code}</strong>: {appliedCoupon.text}</span>
              <button onClick={handleRemoveCoupon} className="hover:text-destructive transition ml-1">
                <X className="size-3.5" />
              </button>
            </div>
          ) : (
            <div className="flex items-center gap-2 w-full md:w-auto">
              <div className="relative flex-1 md:w-56">
                <Tag className="size-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
                <input
                  type="text"
                  placeholder="Coupon code (e.g. WELCOME50)"
                  value={couponCode}
                  onChange={(e) => setCouponCode(e.target.value.toUpperCase())}
                  className="w-full pl-8 pr-3 py-1.5 text-xs rounded-full border border-input bg-background focus:outline-none focus:ring-1 focus:ring-primary"
                />
              </div>
              <button
                onClick={() => handleApplyCoupon()}
                disabled={validatingCoupon || !couponCode.trim()}
                className="rounded-full bg-secondary text-secondary-foreground px-4 py-1.5 text-xs font-medium hover:bg-secondary/80 transition disabled:opacity-50"
              >
                {validatingCoupon ? <Loader2 className="size-3 animate-spin" /> : "Apply"}
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Plan Cards Grid */}
      <div className="max-w-6xl mx-auto mb-12">
        {loading ? (
          <div className="flex items-center justify-center p-16 text-muted-foreground">
            <Loader2 className="size-6 animate-spin mr-2" /> Loading plans & pricing...
          </div>
        ) : (
          <div className="grid md:grid-cols-3 gap-6 items-stretch">
            {plans.map((p) => {
              const isCurrent = p.slug === currentPlanSlug;
              const isPopular = p.slug === "growth";
              const priceInfo = formatCurrencyPrice(p.price_inr, p.price_usd, user?.country || "India");

              // Compute final price considering annual discount
              let finalAmount = billingCycle === "annual" ? Math.round(priceInfo.amount * 12 * 0.8) : priceInfo.amount;
              let discountDeduction = 0;
              if (appliedCoupon) {
                discountDeduction = Math.round(finalAmount * (appliedCoupon.discountPercent / 100));
                finalAmount = Math.max(0, finalAmount - discountDeduction);
              }

              return (
                <div
                  key={p.id || p.slug}
                  className={`flex flex-col relative rounded-3xl border bg-card p-7 transition-all duration-300 ${
                    isPopular ? "ring-2 ring-primary shadow-lg scale-[1.02] bg-primary/[0.02]" : "hover:shadow-md"
                  }`}
                >
                  {isPopular && (
                    <div className="absolute top-4 right-4 bg-primary text-primary-foreground text-[11px] font-semibold px-2.5 py-0.5 rounded-full shadow-sm">
                      Most Popular
                    </div>
                  )}

                  <h3 className="font-serif text-2xl font-semibold">{p.name}</h3>
                  <p className="text-xs text-muted-foreground mt-1">
                    {p.slug === "starter" ? "For single-outlet businesses" : p.slug === "growth" ? "For scaling multi-location brands" : "For enterprise chains & franchises"}
                  </p>

                  <div className="mt-5">
                    <div className="flex items-baseline gap-1">
                      <span className="font-serif text-4xl font-bold">{priceInfo.symbol}{finalAmount.toLocaleString()}</span>
                      <span className="text-xs text-muted-foreground">/{billingCycle === "annual" ? "year" : "month"}</span>
                    </div>

                    {appliedCoupon && (
                      <div className="text-xs text-emerald-600 font-medium mt-1 flex items-center gap-1">
                        <Sparkles className="size-3" /> Includes {appliedCoupon.discountPercent}% off ({appliedCoupon.code})
                      </div>
                    )}
                  </div>

                  <div className="mt-6 h-px bg-border" />

                  <ul className="mt-6 space-y-3 text-xs flex-1">
                    <li className="flex gap-2.5 font-medium text-foreground">
                      <CheckCircle2 className="size-4 text-primary shrink-0 mt-0.5" />
                      <span>{p.locations_limit} Connected Location{p.locations_limit > 1 ? "s" : ""}</span>
                    </li>
                    <li className="flex gap-2.5 font-medium text-foreground">
                      <CheckCircle2 className="size-4 text-primary shrink-0 mt-0.5" />
                      <span>{p.reviews_limit.toLocaleString()} AI Reviews/Month</span>
                    </li>
                    {p.features.map((f, i) => (
                      <li key={i} className="flex gap-2.5 text-muted-foreground">
                        <CheckCircle2 className="size-4 text-primary/70 shrink-0 mt-0.5" />
                        <span>{f}</span>
                      </li>
                    ))}
                  </ul>

                  <button
                    onClick={() => {
                      if (!isCurrent) {
                        setSelectedPlanForUpgrade(p);
                      }
                    }}
                    disabled={isCurrent}
                    className={`mt-8 w-full rounded-full py-3 text-xs font-semibold transition flex items-center justify-center gap-1.5 ${
                      isCurrent
                        ? "bg-muted text-muted-foreground cursor-default border border-border"
                        : "bg-primary text-primary-foreground hover:opacity-90 shadow-sm"
                    }`}
                  >
                    {isCurrent ? "Active Plan" : `Select ${p.name}`}
                  </button>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Invoices and Billing History */}
      <div className="card-soft p-6 mb-10">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h3 className="font-serif text-lg font-semibold flex items-center gap-2">
              <Receipt className="size-4 text-primary" /> Invoice & Payment History
            </h3>
            <p className="text-xs text-muted-foreground mt-0.5">Real-time receipts generated for your account.</p>
          </div>
        </div>

        {invoices.length === 0 ? (
          <div className="text-center py-8 text-xs text-muted-foreground bg-muted/20 rounded-xl border border-dashed border-border">
            No previous invoices yet. Upgrading or renewing your subscription will log invoices here.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead>
                <tr className="border-b border-border text-muted-foreground">
                  <th className="py-2.5 font-medium">Invoice #</th>
                  <th className="py-2.5 font-medium">Plan</th>
                  <th className="py-2.5 font-medium">Cycle</th>
                  <th className="py-2.5 font-medium">Date</th>
                  <th className="py-2.5 font-medium">Amount</th>
                  <th className="py-2.5 font-medium">Method</th>
                  <th className="py-2.5 font-medium">Status</th>
                  <th className="py-2.5 font-medium text-right">Receipt</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/60">
                {invoices.map((inv) => (
                  <tr key={inv.id || inv.invoice_number} className="hover:bg-muted/30 transition">
                    <td className="py-3 font-mono font-semibold text-primary">{inv.invoice_number}</td>
                    <td className="py-3 font-medium">{inv.plan_name}</td>
                    <td className="py-3 capitalize text-muted-foreground">{inv.billing_cycle}</td>
                    <td className="py-3 text-muted-foreground">{new Date(inv.created_at).toLocaleDateString()}</td>
                    <td className="py-3 font-semibold">{inv.currency === "INR" ? "₹" : "$"}{inv.amount.toLocaleString()}</td>
                    <td className="py-3 text-muted-foreground">{inv.payment_method}</td>
                    <td className="py-3">
                      <span className="px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-600 font-medium text-[11px]">
                        {inv.status}
                      </span>
                    </td>
                    <td className="py-3 text-right">
                      <a
                        href={`http://localhost:8000/api/v1/billing/invoices/${inv.id}/pdf`}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-primary hover:underline font-semibold text-[11px]"
                      >
                        Receipt <ArrowUpRight className="size-3" />
                      </a>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Upgrade Checkout Dialog Modal */}
      {selectedPlanForUpgrade && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-card border border-border w-full max-w-lg rounded-3xl p-6 shadow-2xl space-y-5 animate-in fade-in zoom-in-95">
            <div className="flex items-center justify-between border-b border-border pb-3">
              <h3 className="font-serif text-xl font-bold">Confirm Subscription</h3>
              <button
                onClick={() => setSelectedPlanForUpgrade(null)}
                className="text-muted-foreground hover:text-foreground transition p-1"
              >
                <X className="size-5" />
              </button>
            </div>

            <div className="p-4 bg-muted/40 rounded-2xl border border-border/80 space-y-2 text-xs">
              <div className="flex justify-between items-center text-sm font-semibold">
                <span>{selectedPlanForUpgrade.name} Plan ({billingCycle})</span>
                <span>
                  {formatCurrencyPrice(
                    billingCycle === "annual" ? selectedPlanForUpgrade.price_inr * 12 * 0.8 : selectedPlanForUpgrade.price_inr,
                    billingCycle === "annual" ? selectedPlanForUpgrade.price_usd * 12 * 0.8 : selectedPlanForUpgrade.price_usd,
                    user?.country || "India"
                  ).formatted}
                </span>
              </div>

              {appliedCoupon && (
                <div className="flex justify-between items-center text-emerald-600">
                  <span>Coupon Discount ({appliedCoupon.code})</span>
                  <span>-{appliedCoupon.discountPercent}%</span>
                </div>
              )}

              <div className="pt-2 border-t border-border flex justify-between items-center text-sm font-bold text-foreground">
                <span>Total Due Now</span>
                <span className="text-primary text-base">
                  {(() => {
                    const price = formatCurrencyPrice(
                      billingCycle === "annual" ? selectedPlanForUpgrade.price_inr * 12 * 0.8 : selectedPlanForUpgrade.price_inr,
                      billingCycle === "annual" ? selectedPlanForUpgrade.price_usd * 12 * 0.8 : selectedPlanForUpgrade.price_usd,
                      user?.country || "India"
                    );
                    let finalVal = price.amount;
                    if (appliedCoupon) {
                      finalVal = Math.max(0, Math.round(finalVal * (1 - appliedCoupon.discountPercent / 100)));
                    }
                    return `${price.symbol}${finalVal.toLocaleString()}`;
                  })()}
                </span>
              </div>
            </div>

            {/* Payment Method Selector */}
            <div className="space-y-2">
              <label className="text-xs font-semibold text-muted-foreground">Select Payment Method</label>
              <div className="grid grid-cols-2 gap-2 text-xs">
                {["Razorpay / Card", "UPI / NetBanking", "Sandbox Test Checkout"].map((method) => (
                  <button
                    key={method}
                    type="button"
                    onClick={() => setPaymentMethod(method)}
                    className={`p-2.5 rounded-xl border text-left font-medium transition ${
                      paymentMethod === method ? "border-primary bg-primary/5 text-primary" : "border-border hover:bg-muted/50"
                    }`}
                  >
                    {method}
                  </button>
                ))}
              </div>
            </div>

            <div className="flex items-center gap-2 text-[11px] text-muted-foreground pt-1">
              <ShieldCheck className="size-4 text-emerald-500 shrink-0" />
              Secure 256-bit checkout. Immediate activation upon confirmation.
            </div>

            <div className="flex items-center gap-3 pt-2">
              <button
                onClick={() => setSelectedPlanForUpgrade(null)}
                className="flex-1 rounded-full border border-border py-2.5 text-xs font-medium hover:bg-muted/50 transition"
              >
                Cancel
              </button>
              <button
                onClick={handleCheckout}
                disabled={processingPayment}
                className="flex-1 rounded-full bg-primary text-primary-foreground py-2.5 text-xs font-semibold hover:opacity-90 transition flex items-center justify-center gap-2 disabled:opacity-50"
              >
                {processingPayment && <Loader2 className="size-4 animate-spin" />}
                {processingPayment ? "Processing..." : "Confirm & Pay"}
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}