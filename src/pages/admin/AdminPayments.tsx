import { useState } from "react";
import { PageHeader, StatCard } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { LoadState } from "@/components/dashboard/LoadState";
import { formatRupees, UNAVAILABLE } from "@/lib/metrics";
import { messageOf, useLoad } from "@/hooks/use-load";
import { apiClient } from "@/lib/api";
import { toast } from "sonner";
import { AdminTable } from "@/pages/admin/AdminTable";
import { PAYMENT_TONES, TEST_MODE, type AdminOverviewData } from "@/lib/admin";
import { displayPlanName } from "@/lib/billing";

interface Payment {
  id: number;
  invoice_number: string;
  customer: string;
  business: string | null;
  plan_name: string;
  billing_cycle: string;
  currency: string;
  amount: number;
  coupon: string | null;
  method: string | null;
  /** See PAYMENT_TONES. */
  status: string;
  message: string | null;
  amount_refunded: number;
  credit: number;
  /** It paid for a plan that is running or waiting. */
  can_end: boolean;
  dispute_id: string | null;
  created_at: string;
  paid_at: string | null;
}

interface DisputeCheck {
  dispute_status: string;
  payment_status: string;
  amount_deducted: number | null;
  amount_refunded: number;
  needs_decision: boolean;
}

const money = (amount: number, currency: string) => (currency === "INR" ? formatRupees(amount) : `${amount.toFixed(2)} ${currency}`);

export default function AdminPayments() {
  const overview = useLoad<AdminOverviewData>("/admin/overview");
  const payments = useLoad<Payment[]>("/admin/payments");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [planFilter, setPlanFilter] = useState("");

  const reload = () => {
    payments.reload();
    overview.reload();
  };

  const send = async (payment: Payment, action: string, question: string, done: string, data?: unknown) => {
    if (!confirm(question)) return;
    try {
      await apiClient(`/admin/payments/${payment.id}/${action}`, { method: "POST", data });
      toast.success(done);
      reload();
    } catch (err) {
      toast.error(messageOf(err));
    }
  };

  const activate = (p: Payment) =>
    send(
      p, "activate",
        `Accept ${p.invoice_number} and start the ${displayPlanName(p.plan_name)} plan for ${p.customer}? To give the money back instead, refund it in the Razorpay Dashboard.`,
      "Payment accepted. The plan has started.",
    );

  const endPlan = (p: Payment) =>
    send(
      p, "end-plan",
      `End the ${displayPlanName(p.plan_name)} plan of ${p.customer} now? This cannot be undone and gives no money back. Refunds are made in the Razorpay Dashboard.`,
      "The plan has ended.",
    );

  const resolve = (p: Payment, outcome: "restore" | "end") =>
    send(
      p, "resolve-dispute",
      outcome === "restore"
        ? `Give ${p.customer} the plan back, with the time it was paused? Check first how the dispute ended.`
        : `End the plan that ${p.invoice_number} paid for? This cannot be undone.`,
      outcome === "restore" ? "The plan runs again." : "The plan has ended.",
      { dispute_id: p.dispute_id, outcome },
    );

  const checkDispute = async (p: Payment) => {
    try {
      const c = await apiClient<DisputeCheck>(`/admin/payments/${p.id}/check-dispute`, { method: "POST" });
      const deducted = c.amount_deducted === null ? "" : `, ${formatRupees(c.amount_deducted)} deducted`;
      toast.info(
        `Razorpay says: dispute ${c.dispute_status}${deducted}; payment ${c.payment_status}, ${formatRupees(c.amount_refunded)} refunded.` +
          (c.needs_decision ? " The outcome is not clear. Please decide." : ""),
        { duration: 20000 },
      );
      reload();
    } catch (err) {
      toast.error(messageOf(err));
    }
  };

  return (
    <>
      <PageHeader title="Payments" subtitle="Checkouts made through Razorpay." />
      <LoadState load={overview} loading="Loading totals...">
        {(data) => {
          const hint = data.payments_live ? "verified payments after refunds, before fees" : UNAVAILABLE;
          return (
            <>
              <div className="grid sm:grid-cols-3 gap-4 mb-4">
                <StatCard label="Revenue, 30 days" value={formatRupees(data.revenue_30_days_inr)} hint={hint} />
                <StatCard label="Revenue, total" value={formatRupees(data.revenue_total_inr)} hint={hint} />
                <StatCard label="Recurring revenue" value="—" hint={UNAVAILABLE} />
              </div>
              {data.payments_to_review > 0 && (
                <p role="status" className="rounded-lg bg-warning/15 p-4 text-sm mb-4">
                  {data.payments_to_review} {data.payments_to_review === 1 ? "payment needs" : "payments need"} a decision: the money does not
                  fit the order, or a dispute was closed without a clear outcome. Decide below, or refund it in the Razorpay Dashboard.
                </p>
              )}
              <p className="text-xs text-muted-foreground mb-6">
                Plans are paid once per period and do not renew automatically, so there is no recurring revenue.
                {!data.payments_live && ` ${TEST_MODE}`}
              </p>
            </>
          );
        }}
      </LoadState>
      <LoadState load={payments} loading="Loading payments...">
        {(rows) => {
          const query = search.trim().toLocaleLowerCase();
          const filtered = rows.filter((payment) => {
            const matchesSearch = !query || [
              payment.invoice_number, payment.customer, payment.business, payment.plan_name,
              payment.coupon, payment.method, payment.status,
            ].some((value) => value?.toLocaleLowerCase().includes(query));
            return matchesSearch &&
              (!statusFilter || payment.status === statusFilter) &&
              (!planFilter || displayPlanName(payment.plan_name) === planFilter);
          });
          const statuses = [...new Set(rows.map((payment) => payment.status))].sort();
          const plans = [...new Set(rows.map((payment) => displayPlanName(payment.plan_name)))].sort();
          const hasFilters = Boolean(search || statusFilter || planFilter);
          return (
          <>
            <div className="card-soft p-4 mb-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-[minmax(14rem,1fr)_repeat(2,minmax(10rem,14rem))_auto]">
              <input
                type="search"
                aria-label="Search payments"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Search invoice, customer, business..."
                className="min-w-0 rounded-full border border-input bg-background px-4 py-2 text-sm"
              />
              <select
                aria-label="Payment status filter"
                value={statusFilter}
                onChange={(event) => setStatusFilter(event.target.value)}
                className="min-w-0 rounded-full border border-input bg-background px-3 py-2 text-sm"
              >
                <option value="">All statuses</option>
                {statuses.map((status) => <option key={status} value={status}>{status}</option>)}
              </select>
              <select
                aria-label="Payment plan filter"
                value={planFilter}
                onChange={(event) => setPlanFilter(event.target.value)}
                className="min-w-0 rounded-full border border-input bg-background px-3 py-2 text-sm"
              >
                <option value="">All plans</option>
                {plans.map((plan) => <option key={plan} value={plan}>{plan}</option>)}
              </select>
              {hasFilters && (
                <button
                  type="button"
                  onClick={() => { setSearch(""); setStatusFilter(""); setPlanFilter(""); }}
                  className="rounded-full border border-border px-4 py-2 text-sm font-medium hover:bg-muted"
                >
                  Clear filters
                </button>
              )}
            </div>
            <AdminTable
              rows={filtered}
              rowKey={(p) => p.id}
              empty={hasFilters ? "No payments match these filters." : "No checkouts yet."}
              columns={[
                { head: "Invoice", cell: (p) => p.invoice_number, className: "font-mono text-xs" },
                {
                  head: "Customer",
                  cell: (p) => (
                    <>
                      <div className="font-medium">{p.customer}</div>
                      <div className="text-xs text-muted-foreground">{p.business}</div>
                    </>
                  ),
                },
                { head: "Plan", cell: (p) => `${displayPlanName(p.plan_name)}, ${p.billing_cycle}` },
                {
                  head: "Amount",
                  cell: (p) => (
                    <>
                      {money(p.amount, p.currency)}
                      {p.credit > 0 && <div className="text-xs text-muted-foreground">{money(p.credit, p.currency)} credit</div>}
                      {p.amount_refunded > 0 && <div className="text-xs text-muted-foreground">{money(p.amount_refunded, p.currency)} refunded</div>}
                    </>
                  ),
                },
                { head: "Coupon", cell: (p) => p.coupon || "—" },
                { head: "Method", cell: (p) => p.method || "—" },
                {
                  head: "Status",
                  cell: (p) => (
                    <>
                      <StatusBadge tone={PAYMENT_TONES[p.status]}>{p.status}</StatusBadge>
                      {p.message && <div className="text-xs text-muted-foreground mt-1">{p.message}</div>}
                      {p.status === "Needs decision" && (
                        <button onClick={() => activate(p)} className="text-xs font-medium underline mt-1">Accept and start the plan</button>
                      )}
                      <div className="flex flex-wrap gap-x-3">
                        {(p.status === "Disputed" || p.status === "Dispute closed") && (
                          <button onClick={() => checkDispute(p)} className="text-xs font-medium underline mt-1">Check at Razorpay</button>
                        )}
                        {p.status === "Dispute closed" && (
                          <>
                            <button onClick={() => resolve(p, "restore")} className="text-xs font-medium underline mt-1">Restore the plan</button>
                            <button onClick={() => resolve(p, "end")} className="text-xs font-medium underline mt-1">End the plan</button>
                          </>
                        )}
                        {p.can_end && p.status !== "Dispute closed" && (
                          <button onClick={() => endPlan(p)} className="text-xs font-medium underline mt-1">End the plan</button>
                        )}
                      </div>
                    </>
                  ),
                },
                { head: "Date", cell: (p) => new Date(p.paid_at ?? p.created_at).toLocaleDateString(), className: "whitespace-nowrap" },
              ]}
            />
            <p className="text-xs text-muted-foreground mt-3">
              The latest 200 are listed. &ldquo;Unverified&rdquo; is marked as paid without a payment confirmed by Razorpay and is not counted as revenue.
            </p>
          </>
        );}}
      </LoadState>
    </>
  );
}
