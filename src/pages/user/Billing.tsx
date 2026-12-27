import { useCallback, useEffect, useState, type ReactNode } from "react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { ArrowUpRight, CheckCircle2, Loader2, Receipt, RefreshCw } from "lucide-react";
import AvailableOffers from "@/components/billing/AvailableOffers";
import { CheckoutDialog } from "@/components/billing/CheckoutDialog";
import { UpcomingLocations } from "@/components/billing/UpcomingLocations";
import { LoadError } from "@/components/dashboard/LoadState";
import { PageHeader } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { messageOf } from "@/hooks/use-load";
import { apiClient, apiClientRaw } from "@/lib/api";
import {
  customerPlans, displayPlanName, formatDay, formatMoney, INVOICE_STATES, PLAN_CHANGED_EVENT, planState,
  type BillingCycle, type Invoice, type PaymentResult, type Plan, type Subscription,
} from "@/lib/billing";

export default function Billing() {
  const [searchParams] = useSearchParams();
  const [data, setData] = useState<{ plans: Plan[]; invoices: Invoice[]; subscription: Subscription } | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [cycle, setCycle] = useState<BillingCycle>("monthly");
  const [selected, setSelected] = useState<Plan | null>(null);
  const [checking, setChecking] = useState<number | null>(null);

  const load = useCallback(async () => {
    try {
      const [plans, invoices, subscription] = await Promise.all([
        apiClient<Plan[]>("/plans"),
        apiClient<Invoice[]>("/billing/invoices"),
        apiClient<Subscription>("/billing/subscription"),
      ]);
      setData({ plans: customerPlans(plans), invoices, subscription });
      setLoadError(null);
    } catch (err) {
      setLoadError(messageOf(err));
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const changed = () => {
    window.dispatchEvent(new Event(PLAN_CHANGED_EVENT));
    load();
  };

  const checkPayment = async (invoice: Invoice) => {
    setChecking(invoice.id);
    try {
      const { result, message } = await apiClient<PaymentResult>(`/billing/invoices/${invoice.id}/check`, { method: "POST" });
      if (result === "active") toast.success(message);
      else toast.info(message);
      changed();
    } catch (err) {
      toast.error(messageOf(err));
    } finally {
      setChecking(null);
    }
  };

  /**
   * Fetched rather than linked, so that a failure is shown here. The new page inherits our
   * Content-Security-Policy.
   */
  const openReceipt = async (invoice: Invoice) => {
    try {
      const response = await apiClientRaw(`/billing/invoices/${invoice.id}/pdf`);
      const blobUrl = URL.createObjectURL(new Blob([await response.text()], { type: "text/html" }));
      window.open(blobUrl, "_blank", "noopener,noreferrer");
      window.setTimeout(() => URL.revokeObjectURL(blobUrl), 60_000);
    } catch (err) {
      toast.error(messageOf(err));
    }
  };

  const header = <PageHeader title="Billing & Subscription" subtitle="Your plan, prices and payments." />;

  if (!data) {
    return (
      <>
        {header}
        {loadError ? (
          <LoadError message={loadError} onRetry={load} />
        ) : (
          <div className="flex items-center justify-center p-16 text-muted-foreground">
            <Loader2 className="size-6 animate-spin mr-2" /> Loading your plan...
          </div>
        )}
      </>
    );
  }

  const { subscription: current, invoices, plans } = data;
  const saving = plans[0] ? Math.round(100 - (plans[0].price_inr_annual / (plans[0].price_inr * 12)) * 100) : 0;
  const waiting = invoices.find((i) => i.state === "pending");

  return (
    <>
      {header}
      {loadError && <LoadError message={`This page may be out of date. ${loadError}`} onRetry={load} />}

      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-4">
        <Card label="Plan">
          {current.kind === "trial" ? "Free trial" : displayPlanName(current.plan_name)}
          {current.billing_cycle && <span className="ml-2 text-xs font-normal text-muted-foreground">{current.billing_cycle}</span>}
          <div className="mt-2">
            <StatusBadge tone={!current.has_access ? "cancelled" : current.kind === "paid" ? "paid" : "trial"}>{planState(current)}</StatusBadge>
          </div>
        </Card>
        <Card
          label={current.has_access || current.on_hold ? "Ends on" : "Ended on"}
          hint={current.on_hold ? "The remaining time stands still during the dispute." : "No automatic renewal: nothing is charged unless you pay here."}
        >
          {current.on_hold ? "Paused" : formatDay(current.ends_at)}
        </Card>
        <Card
          label="Locations"
          hint={current.locations_used > current.locations_limit ? "Those beyond your plan are paused. See Google Business." : "in use, of those in your plan"}
        >
          {current.locations_used} of {current.locations_limit}
        </Card>
        <Card label="Reviews this month" hint="new manual and Google reviews, of those in your plan.">
          {current.reviews_used.toLocaleString("en-IN")} of {current.reviews_limit.toLocaleString("en-IN")}
        </Card>
      </div>

      {current.upcoming.map((period) => (
        <p key={period.starts_at} className="text-sm text-muted-foreground mb-2">
          Already paid: {displayPlanName(period.plan_name)} from {formatDay(period.starts_at)} to {formatDay(period.ends_at)}.
        </p>
      ))}
      {current.choices.map((period) => (
        <UpcomingLocations
          key={`${period.invoice_id}:${period.location_ids}`}
          period={{ ...period, plan_name: displayPlanName(period.plan_name) }}
          onSaved={changed}
        />
      ))}
      {!current.prices_confirmed && (
        <p className="rounded-lg bg-warning/15 p-4 text-sm mb-4">The prices and limits below are provisional and may still change.</p>
      )}
      {waiting && (
        <p role="status" className="rounded-lg bg-warning/15 p-4 text-sm mb-4">
          Razorpay has not confirmed your payment {waiting.invoice_number} yet. Your plan starts when it does. Please do not pay again.
        </p>
      )}

      <div className="flex items-center gap-3 my-6">
        <span className="text-sm font-medium">Pay per</span>
        <div className="bg-muted p-1 rounded-full flex items-center border border-border">
          {(["monthly", "annual"] as const).map((c) => (
            <button
              key={c}
              onClick={() => setCycle(c)}
              aria-pressed={cycle === c}
              className={`px-4 py-1.5 rounded-full text-xs font-medium transition ${cycle === c ? "bg-card shadow-sm font-semibold" : "text-muted-foreground hover:text-foreground"}`}
            >
              {c === "monthly" ? "Month" : `Year${saving > 0 ? ` (save ${saving}%)` : ""}`}
            </button>
          ))}
        </div>
      </div>

      {plans.length === 0 ? (
        <p role="alert" className="card-soft p-6 mb-12 text-sm text-muted-foreground">
          No Growth or Pro plans are currently available. Please contact support.
        </p>
      ) : (
      <div className={`grid gap-6 mb-12 ${plans.length > 2 ? "md:grid-cols-3" : "md:grid-cols-2"}`}>
        {plans.map((p) => {
          const running = current.kind === "paid" && current.has_access && p.slug === current.plan_slug;
          return (
            <div key={p.id} className="flex flex-col rounded-3xl border bg-card p-7">
              <h3 className="font-serif text-2xl font-semibold">{p.name}</h3>
              <div className="mt-5 flex items-baseline gap-1">
                <span className="font-serif text-4xl font-bold">{formatMoney(cycle === "annual" ? p.price_inr_annual : p.price_inr)}</span>
                <span className="text-xs text-muted-foreground">
                  for {cycle === "annual" ? "365" : "30"} days{!current.prices_confirmed && ", provisional"}
                </span>
              </div>
              <ul className="mt-6 pt-6 border-t border-border space-y-3 text-xs flex-1">
                {[
                  `${p.locations_limit} ${p.locations_limit === 1 ? "location" : "locations"}`,
                  `${p.reviews_limit.toLocaleString("en-IN")} new reviews per calendar month`,
                  ...p.features,
                ].map((feature) => (
                  <li key={feature} className="flex gap-2.5">
                    <CheckCircle2 className="size-4 text-primary shrink-0 mt-0.5" /> {feature}
                  </li>
                ))}
              </ul>
              <button
                onClick={() => setSelected(p)}
                disabled={!!waiting || current.on_hold}
                className="mt-8 w-full rounded-full py-3 text-xs font-semibold bg-primary text-primary-foreground hover:opacity-90 disabled:opacity-50"
              >
                {running ? `Extend ${p.name}` : `Select ${p.name}`}
              </button>
            </div>
          );
        })}
      </div>
      )}

      <AvailableOffers />

      <div className="card-soft p-6 my-10">
        <h3 className="font-serif text-lg font-semibold flex items-center gap-2 mb-4">
          <Receipt className="size-4 text-primary" /> Payment history
        </h3>
        {invoices.length === 0 ? (
          <p className="text-center py-8 text-xs text-muted-foreground">No payments yet. They appear here when you choose a plan.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead>
                <tr className="border-b border-border text-muted-foreground">
                  {["Number", "Plan", "Date", "Amount", "Period", "Status", ""].map((head) => <th key={head} className="py-2.5 pr-4 font-medium">{head}</th>)}
                </tr>
              </thead>
              <tbody className="divide-y divide-border/60">
                {invoices.map((i) => (
                  <tr key={i.id}>
                    <td className="py-3 pr-4 font-mono">{i.invoice_number}</td>
                    <td className="py-3 pr-4">{displayPlanName(i.plan_name)}, {i.billing_cycle}</td>
                    <td className="py-3 pr-4 whitespace-nowrap">{formatDay(i.paid_at ?? i.created_at)}</td>
                    <td className="py-3 pr-4">
                      <div className="font-semibold">{formatMoney(i.amount, i.currency)}</div>
                      {i.credit > 0 && <div className="text-muted-foreground">{formatMoney(i.credit, i.currency)} credit from an earlier plan</div>}
                      {i.amount_refunded > 0 && <div className="text-muted-foreground">{formatMoney(i.amount_refunded, i.currency)} refunded</div>}
                    </td>
                    <td className="py-3 pr-4 text-muted-foreground">
                      {i.period_start && ["paid", "partly_refunded", "disputed"].includes(i.state) ? `${formatDay(i.period_start)} – ${formatDay(i.period_end)}` : "—"}
                    </td>
                    <td className="py-3 pr-4">
                      <StatusBadge tone={INVOICE_STATES[i.state].tone}>{INVOICE_STATES[i.state].label}</StatusBadge>
                      {i.message && <div className="mt-1 text-muted-foreground max-w-xs">{i.message}</div>}
                    </td>
                    <td className="py-3 text-right whitespace-nowrap">
                      {i.has_receipt && (
                        <button onClick={() => openReceipt(i)} className="inline-flex items-center gap-1 text-primary hover:underline font-semibold">
                          Receipt <ArrowUpRight className="size-3" />
                        </button>
                      )}
                      {i.can_check && (
                        <button onClick={() => checkPayment(i)} disabled={checking !== null} className="inline-flex items-center gap-1 text-primary hover:underline font-semibold disabled:opacity-50">
                          <RefreshCw className={`size-3 ${checking === i.id ? "animate-spin" : ""}`} /> Check payment
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {selected && (
        <CheckoutDialog
          plan={selected}
          cycle={cycle}
          subscription={current}
          initialCoupon={searchParams.get("coupon") ?? ""}
          onClose={() => setSelected(null)}
          onChanged={changed}
        />
      )}
    </>
  );
}

function Card({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <div className="card-soft p-5">
      <div className="text-xs uppercase tracking-wider text-muted-foreground font-medium">{label}</div>
      <div className="mt-2 text-lg font-semibold">{children}</div>
      {hint && <div className="text-xs text-muted-foreground mt-1">{hint}</div>}
    </div>
  );
}
