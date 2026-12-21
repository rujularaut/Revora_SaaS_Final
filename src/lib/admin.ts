export interface AdminOverviewData {
  total_users: number;
  payments_live: boolean;
  paid_users: number | null;
  /** Money that does not fit its order, and disputes that closed without a clear outcome. */
  payments_to_review: number;
  trial_users: number;
  ended_users: number;
  total_businesses: number;
  total_locations: number;
  reviews_per_month: number | null;
  replies_per_month: number;
  revenue_total_inr: number | null;
  revenue_30_days_inr: number | null;
  recent_signups: Array<{ id: string; name: string; email: string; business_name?: string | null; status: string }>;
}

export const TEST_MODE = "Razorpay is not in live mode, so there are no real payments to count.";

export const PAYMENT_TONES: Record<string, string> = {
  Paid: "paid",
  "Test payment": "neutral",
  Unverified: "pending",
  Failed: "failed",
  Refunded: "neutral",
  "Partly refunded": "paid",
  Disputed: "pending",
  "Dispute closed": "failed",
  Upgraded: "neutral",
  Ended: "neutral",
  Paused: "pending",
  "Dispute lost": "failed",
  "Needs decision": "failed",
  "Paid twice": "failed",
  "Not confirmed": "pending",
  "Not completed": "neutral",
  Trial: "trial",
  "Trial ended": "cancelled",
  "Plan ended": "cancelled",
};
