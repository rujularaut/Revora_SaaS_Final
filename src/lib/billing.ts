/** What the backend says about plans and payments. Prices, limits and discounts are never calculated here. */

export type BillingCycle = "monthly" | "annual";

export interface Plan {
  id: string;
  name: string;
  slug: string;
  price_inr: number;
  /** For a whole year. */
  price_inr_annual: number;
  locations_limit: number;
  reviews_limit: number;
  features: string[];
}

export const CUSTOMER_PLAN_SLUGS = ["growth", "scale"] as const;

export const isCustomerPlan = (plan: Pick<Plan, "slug">) =>
  CUSTOMER_PLAN_SLUGS.includes(plan.slug as (typeof CUSTOMER_PLAN_SLUGS)[number]);

export const customerPlans = (plans: Plan[]) => plans.filter(isCustomerPlan);

/** Keeps historical records readable without presenting a retired plan as an offer. */
export const displayPlanName = (name: string) =>
  name.trim().toLowerCase() === "starter" ? "Legacy plan" : name;

export interface Subscription {
  /** "unverified": activated by an old version without a payment. */
  kind: "trial" | "paid" | "unverified";
  has_access: boolean;
  /** The payment for the running plan is disputed: the plan and its time are paused. */
  on_hold: boolean;
  plan_slug: string;
  plan_name: string;
  billing_cycle: BillingCycle | null;
  ends_at: string | null;
  upcoming: { plan_name: string; starts_at: string; ends_at: string }[];
  /** Paid periods that have not begun and cover fewer locations than there are. */
  choices: { invoice_id: number; plan_name: string; starts_at: string; limit: number; location_ids: number[] }[];
  locations_limit: number;
  locations_used: number;
  reviews_limit: number;
  /** Manual reviews and newly imported Google reviews used this month. */
  reviews_used: number;
  prices_confirmed: boolean;
}

/** What the choice of locations needs from GET /locations, the oldest first. */
export interface OwnLocation {
  id: number;
  name: string;
  city: string;
  in_plan: boolean;
}

export interface Quote {
  plan_name: string;
  base_paise: number;
  discount_paise: number;
  /** For the unused time of a smaller plan. What the price does not need becomes extra time. */
  credit_paise: number;
  extra_seconds: number;
  total_paise: number;
  coupon: { code: string; description: string } | null;
  prices_confirmed: boolean;
  /** False: real payments are blocked until the prices are confirmed. */
  can_pay: boolean;
  starts_now: boolean;
  locations_paused: number;
}

export type InvoiceState =
  | "open" | "expired" | "pending" | "paid" | "partly_refunded" | "refunded" | "failed"
  | "disputed" | "dispute_closed" | "dispute_lost" | "upgraded" | "ended" | "review" | "unverified";

export interface Invoice {
  id: number;
  invoice_number: string;
  plan_name: string;
  billing_cycle: BillingCycle;
  currency: string;
  amount: number;
  state: InvoiceState;
  amount_refunded: number;
  credit: number;
  razorpay_method: string | null;
  created_at: string;
  paid_at: string | null;
  period_start: string | null;
  period_end: string | null;
  message: string | null;
  can_check: boolean;
  has_receipt: boolean;
}

export interface PaymentResult {
  /** "active" means that Razorpay confirmed the payment to our server. */
  result: "active" | "pending" | "review" | "failed" | "refunded" | "disputed" | "ended" | "not_completed";
  message: string;
}

export const INVOICE_STATES: Record<InvoiceState, { label: string; tone: string }> = {
  paid: { label: "Paid", tone: "paid" },
  partly_refunded: { label: "Partly refunded", tone: "paid" },
  refunded: { label: "Refunded", tone: "neutral" },
  disputed: { label: "Paid, disputed", tone: "pending" },
  dispute_closed: { label: "Paid, dispute being checked", tone: "pending" },
  upgraded: { label: "Paid, used for an upgrade", tone: "neutral" },
  ended: { label: "Paid, plan ended", tone: "neutral" },
  dispute_lost: { label: "Charged back", tone: "failed" },
  review: { label: "Being checked", tone: "pending" },
  pending: { label: "Not confirmed yet", tone: "pending" },
  failed: { label: "Failed", tone: "failed" },
  open: { label: "Not paid", tone: "neutral" },
  expired: { label: "Not completed", tone: "neutral" },
  unverified: { label: "Not verified", tone: "pending" },
};

export const formatMoney = (amount: number, currency = "INR") =>
  currency === "INR"
    ? `₹${amount.toLocaleString("en-IN", { minimumFractionDigits: Number.isInteger(amount) ? 0 : 2, maximumFractionDigits: 2 })}`
    : `${amount.toFixed(2)} ${currency}`;

export const formatDay = (value: string | null) =>
  value ? new Date(value).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }) : "—";

/** "12 days", or hours when it is less than two days. */
export const formatTime = (seconds: number) => {
  const days = Math.floor(seconds / 86400);
  if (days >= 2) return `${days} days`;
  const hours = Math.floor(seconds / 3600);
  return hours === 1 ? "1 hour" : `${hours} hours`;
};

export const planState = (s: Subscription) =>
  s.on_hold ? "Paused" : `${s.kind === "trial" ? "Trial" : s.kind === "paid" ? "Paid plan" : "Plan without a verified payment"}${s.has_access ? "" : " ended"}`;

/** Sent after a payment, so that the notice above every page asks again. */
export const PLAN_CHANGED_EVENT = "tickreply:plan-changed";
