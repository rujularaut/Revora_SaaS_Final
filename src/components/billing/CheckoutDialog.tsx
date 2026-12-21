import { useCallback, useEffect, useRef, useState } from "react";
import { Loader2, ShieldCheck, Tag, X } from "lucide-react";
import { toast } from "sonner";
import { LocationChoice } from "@/components/billing/LocationChoice";
import { ApiRequestError, apiClient } from "@/lib/api";
import { formatDay, formatMoney, formatTime, type BillingCycle, type OwnLocation, type PaymentResult, type Plan, type Quote, type Subscription } from "@/lib/billing";
import { messageOf } from "@/hooks/use-load";

const RAZORPAY_CHECKOUT_URL = "https://checkout.razorpay.com/v1/checkout.js";

interface RazorpayCheckout {
  open: () => void;
  on: (event: "payment.failed", handler: (failure: { error?: { description?: string } }) => void) => void;
}

declare global {
  interface Window {
    Razorpay?: new (options: Record<string, unknown>) => RazorpayCheckout;
  }
}

interface Order {
  /** null: the credit covered the price, and the plan has started. */
  order_id: string | null;
  amount: number;
  currency: string;
  key_id: string;
  invoice_number: string;
  prefill: { name?: string; email?: string; contact?: string };
}

interface CheckoutResult {
  razorpay_order_id: string;
  razorpay_payment_id: string;
  razorpay_signature: string;
}

/** Loads Razorpay Checkout once and resolves to whether it can be used. */
function loadRazorpayCheckout(): Promise<boolean> {
  return new Promise((resolve) => {
    if (window.Razorpay) return resolve(true);
    document.querySelector(`script[src="${RAZORPAY_CHECKOUT_URL}"]`)?.remove(); // An attempt that failed
    const script = document.createElement("script");
    script.src = RAZORPAY_CHECKOUT_URL;
    script.async = true;
    script.onload = () => resolve(Boolean(window.Razorpay));
    script.onerror = () => resolve(false);
    document.body.appendChild(script);
  });
}

interface Props {
  plan: Plan;
  cycle: BillingCycle;
  subscription: Subscription;
  initialCoupon: string;
  onClose: () => void;
  /** Something about the payments may have changed. */
  onChanged: () => void;
}

/** Shows what the server would charge, and starts the payment at Razorpay. */
export function CheckoutDialog({ plan, cycle, subscription, initialCoupon, onClose, onChanged }: Props) {
  const [quote, setQuote] = useState<Quote | null>(null);
  const [quoteError, setQuoteError] = useState<string | null>(null);
  // A year already has its discount; the server refuses coupons for it.
  const [code, setCode] = useState(cycle === "monthly" ? initialCoupon : "");
  const [couponError, setCouponError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [locations, setLocations] = useState<OwnLocation[] | null>(null);
  const [kept, setKept] = useState<number[]>([]);
  const started = useRef(false);

  const ask = useCallback(
    (coupon?: string) =>
      apiClient<Quote>("/billing/quote", {
        method: "POST",
        data: { plan_slug: plan.slug, billing_cycle: cycle, coupon_code: coupon || undefined },
      }),
    [plan.slug, cycle],
  );

  const load = useCallback(
    async (coupon?: string) => {
      setBusy(true);
      setCouponError(null);
      setQuoteError(null);
      try {
        setQuote(await ask(coupon));
      } catch (err) {
        if (coupon) setCouponError(messageOf(err));
        try {
          // The price without the coupon that was refused.
          if (coupon) setQuote(await ask());
          else throw err;
        } catch (failure) {
          setQuote(null);
          setQuoteError(messageOf(failure));
        }
      } finally {
        setBusy(false);
      }
    },
    [ask],
  );

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    load(cycle === "monthly" ? initialCoupon.trim() : "");
  }, [load, initialCoupon, cycle]);

  const mustChoose = (quote?.locations_paused ?? 0) > 0;
  useEffect(() => {
    if (!mustChoose) return;
    let active = true;
    apiClient<OwnLocation[]>("/locations")
      .then((all) => {
        if (!active) return;
        setLocations(all);
        // First those that work now, then the oldest.
        setKept([...all.filter((l) => l.in_plan), ...all.filter((l) => !l.in_plan)].slice(0, plan.locations_limit).map((l) => l.id));
      })
      .catch(() => {}); // Then nothing is sent, and the server keeps the oldest, as written below.
    return () => {
      active = false;
    };
  }, [mustChoose, plan.locations_limit]);

  const verify = async (paid: CheckoutResult) => {
    try {
      const { result, message } = await apiClient<PaymentResult>("/billing/razorpay/verify", { method: "POST", data: paid });
      if (result === "active") toast.success(message);
      else if (result === "pending") toast.info(message, { duration: 10000 });
      else toast.error(message, { duration: 10000 });
    } catch (err) {
      toast.error(`${messageOf(err)} Your payment is listed below; please check it there before you pay again.`, { duration: 10000 });
    }
    onClose();
    onChanged();
  };

  const pay = async () => {
    if (!quote) return;
    setBusy(true);
    try {
      // The server calculates the amount again. It gets the total shown here only to refuse the
      // order if that is no longer right.
      const order = await apiClient<Order>("/billing/razorpay/order", {
        method: "POST",
        data: {
          plan_slug: plan.slug, billing_cycle: cycle, coupon_code: quote.coupon?.code,
          expected_total_paise: quote.total_paise,
          location_ids: mustChoose && locations ? kept : undefined,
        },
      });
      if (order.order_id === null) {
        toast.success(`Your ${plan.name} plan has started.`);
        onClose();
        onChanged();
        return;
      }
      if (!(await loadRazorpayCheckout()) || !window.Razorpay) {
        toast.error("Could not load the Razorpay checkout. Please check your connection and try again.");
        setBusy(false);
        onChanged();
        return;
      }
      const razorpay = new window.Razorpay({
        key: order.key_id,
        amount: order.amount,
        currency: order.currency,
        order_id: order.order_id,
        name: "TickReply",
        description: `${plan.name} plan (${cycle})`,
        prefill: order.prefill,
        theme: { color: "#0f172a" },
        handler: verify,
        modal: {
          ondismiss: () => {
            setBusy(false);
            onChanged();
            toast.info("The checkout was closed. If you did pay, choose “Check payment” in the payment history.", { duration: 10000 });
          },
        },
      });
      // Razorpay's window stays open for another try, so nothing is reset here.
      razorpay.on("payment.failed", (failure) => toast.error(failure?.error?.description || "The payment failed."));
      razorpay.open();
    } catch (err) {
      toast.error(messageOf(err));
      if (err instanceof ApiRequestError && err.code === "PRICE_CHANGED") {
        await load(quote.coupon?.code);
        return;
      }
      setBusy(false);
      onChanged();
    }
  };

  const onTrial = subscription.kind === "trial" && subscription.has_access;

  return (
    <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-xs flex items-center justify-center p-4">
      <div role="dialog" aria-modal="true" aria-label="Confirm payment" className="bg-card border border-border w-full max-w-lg max-h-full overflow-y-auto rounded-3xl p-6 shadow-2xl space-y-5">
        <div className="flex items-center justify-between border-b border-border pb-3">
          <h3 className="font-serif text-xl font-bold">Confirm payment</h3>
          <button onClick={onClose} aria-label="Close" className="text-muted-foreground hover:text-foreground transition p-1">
            <X className="size-5" />
          </button>
        </div>

        {quoteError ? (
          <p role="alert" className="text-sm text-destructive">
            {quoteError} <button onClick={() => load()} className="underline">Try again</button>
          </p>
        ) : !quote ? (
          <div className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="size-4 animate-spin" /> Calculating the price...</div>
        ) : (
          <>
            <div className="p-4 bg-muted/40 rounded-2xl border border-border/80 space-y-2 text-xs">
              <div className="flex justify-between text-sm font-semibold">
                <span>{quote.plan_name} plan ({cycle})</span>
                <span>{formatMoney(quote.base_paise / 100)}</span>
              </div>
              {quote.coupon && (
                <div className="flex justify-between gap-4 text-emerald-600">
                  <span>{quote.coupon.code}: {quote.coupon.description}</span>
                  <span className="shrink-0">-{formatMoney(quote.discount_paise / 100)}</span>
                </div>
              )}
              {quote.credit_paise > 0 && (
                <div className="flex justify-between gap-4 text-emerald-600">
                  <span>Credit for the unused time of your current plan</span>
                  <span className="shrink-0">-{formatMoney(quote.credit_paise / 100)}</span>
                </div>
              )}
              {quote.extra_seconds > 0 && (
                <div className="flex justify-between gap-4">
                  <span>The credit that is left becomes extra time</span>
                  <span className="shrink-0">+{formatTime(quote.extra_seconds)}</span>
                </div>
              )}
              <div className="pt-2 border-t border-border flex justify-between text-sm font-bold">
                <span>Total due now</span>
                <span className="text-primary text-base" data-testid="total">{formatMoney(quote.total_paise / 100)}</span>
              </div>
            </div>

            {!quote.prices_confirmed && (
              <p className="rounded-lg bg-warning/15 p-3 text-xs">
                This price is provisional and may still change.{!quote.can_pay && " Plans cannot be bought until the prices are confirmed."}
              </p>
            )}

            {cycle === "annual" ? (
              <p className="text-xs text-muted-foreground">Annual billing already includes a discount. Coupons cannot be added.</p>
            ) : (
            <form
              className="space-y-1"
              onSubmit={(e) => {
                e.preventDefault();
                if (code.trim()) load(code.trim());
              }}
            >
              <div className="flex items-center gap-2">
                <div className="relative flex-1">
                  <Tag className="size-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
                  <input
                    aria-label="Coupon code"
                    placeholder="Coupon code"
                    value={code}
                    onChange={(e) => setCode(e.target.value.toUpperCase())}
                    className="w-full pl-8 pr-3 py-2 text-xs rounded-full border border-input bg-background"
                  />
                </div>
                {quote.coupon ? (
                  <button type="button" disabled={busy} onClick={() => { setCode(""); load(); }} className="rounded-full bg-secondary px-4 py-2 text-xs font-medium disabled:opacity-50">
                    Remove
                  </button>
                ) : (
                  <button type="submit" disabled={busy || !code.trim()} className="rounded-full bg-secondary px-4 py-2 text-xs font-medium disabled:opacity-50">
                    Apply
                  </button>
                )}
              </div>
              {couponError && <p role="alert" className="text-xs text-destructive">{couponError}</p>}
            </form>
            )}

            <ul className="text-xs text-muted-foreground space-y-1 list-disc pl-4">
              <li>
                {quote.starts_now
                  ? quote.total_paise === 0 ? "The plan starts at once. There is nothing to pay." : "The plan starts as soon as Razorpay confirms the payment."
                  : `The plan starts when your paid time ends${subscription.upcoming.length ? "" : `, on ${formatDay(subscription.ends_at)}`}.`}
                {" "}It covers {cycle === "annual" ? "365" : "30"} days{quote.extra_seconds > 0 && ` and the extra ${formatTime(quote.extra_seconds)}`} and does not renew by itself.
              </li>
              {quote.starts_now && onTrial && <li>The remaining days of your trial are not credited.</li>}
              {quote.credit_paise > 0 && (
                <li>Your current plan ends when the new one starts. Its unused time is credited here and never paid out.</li>
              )}
              {quote.locations_paused > 0 && (
                <li className="text-foreground font-medium">
                  This plan covers {plan.locations_limit} {plan.locations_limit === 1 ? "location" : "locations"}, so{" "}
                  {quote.locations_paused} {quote.locations_paused === 1 ? "is" : "are"} paused while it runs. Nothing is deleted.{" "}
                  {!locations ? "Without a choice, your oldest locations stay."
                    : quote.starts_now ? "Your choice is fixed for the paid period." : "You can change your choice until the plan starts. Then it is fixed for the paid period."}
                </li>
              )}
              <li>Charged in Indian rupees. You choose UPI, card or net banking at Razorpay.</li>
            </ul>

            {mustChoose && locations && (
              <LocationChoice locations={locations} limit={plan.locations_limit} chosen={kept} onChange={setKept} />
            )}
          </>
        )}

        <div className="flex items-center gap-2 text-[11px] text-muted-foreground">
          <ShieldCheck className="size-4 text-emerald-500 shrink-0" />
          Razorpay handles your payment details. TickReply never sees them.
        </div>

        <div className="flex items-center gap-3">
          <button onClick={onClose} className="flex-1 rounded-full border border-border py-2.5 text-xs font-medium hover:bg-muted/50 transition">Cancel</button>
          <button
            onClick={pay}
            disabled={busy || !quote || !quote.can_pay || (mustChoose && !!locations && kept.length !== plan.locations_limit)}
            className="flex-1 rounded-full bg-primary text-primary-foreground py-2.5 text-xs font-semibold flex items-center justify-center gap-2 disabled:opacity-50"
          >
            {busy && <Loader2 className="size-4 animate-spin" />} {quote?.total_paise === 0 ? "Start the plan" : "Continue to payment"}
          </button>
        </div>
      </div>
    </div>
  );
}
