import { PageHeader, EmptyState } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { CheckCircle2, Package, FileText } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { api, ApiPlan } from "@/lib/api";

export default function Billing() {
  const { data: plans = [] } = useQuery({
    queryKey: ["public-plans"],
    queryFn: api.getPlans,
    refetchInterval: 5000,
  });

  const invoices: any[] = [];

  return (
    <>
      <PageHeader
        title="Billing & Plans"
        subtitle="Manage your subscription, billing details, and invoices."
      />

      {/* Subscription Overview */}
      <div className="grid md:grid-cols-4 gap-4 mb-8">
        <div className="card-soft p-5">
          <div className="text-xs uppercase tracking-wider text-muted-foreground">
            Current Plan
          </div>
          <div className="mt-2 text-xl font-semibold">None</div>
          <div className="text-sm text-muted-foreground mt-1">
            No active subscription
          </div>
        </div>

        <div className="card-soft p-5">
          <div className="text-xs uppercase tracking-wider text-muted-foreground">
            Payment Method
          </div>
          <div className="mt-2 font-medium text-muted-foreground">—</div>
        </div>

        <div className="card-soft p-5">
          <div className="text-xs uppercase tracking-wider text-muted-foreground">
            Next Billing
          </div>
          <div className="mt-2 font-medium text-muted-foreground">—</div>
        </div>

        <div className="card-soft p-5">
          <div className="text-xs uppercase tracking-wider text-muted-foreground">
            Subscription Status
          </div>
          <div className="mt-3">
            <StatusBadge tone="pending">Inactive</StatusBadge>
          </div>
        </div>
      </div>

      {/* Plans */}
      <div className="max-w-5xl mx-auto mb-10">
        <h2 className="font-serif text-2xl mb-6 text-center">Available Plans</h2>
        {plans.length === 0 ? (
          <EmptyState
            icon={Package}
            title="No subscription plans available"
            message="Plans created by administrators will be listed here."
          />
        ) : (
          <div className="grid lg:grid-cols-3 gap-6 items-stretch">
            {plans.map((p: ApiPlan) => (
              <div
                key={p.id}
                className="h-full flex flex-col relative overflow-hidden rounded-3xl border bg-card p-8 transition-all duration-300 hover:shadow-xl"
              >
                <h3 className="font-serif text-2xl">{p.name}</h3>

                <div className="mt-6 flex items-end gap-2">
                  <span className="font-serif text-4xl font-bold">
                    ₹{(p.price_inr / 100).toLocaleString()}
                  </span>
                  <span className="text-muted-foreground pb-1">/month</span>
                </div>

                <div className="mt-6 h-px bg-border" />

                <ul className="mt-6 space-y-3 text-sm flex-1">
                  <li className="flex gap-3">
                    <CheckCircle2 className="size-4 text-teal shrink-0 mt-0.5" />
                    <span>Up to {p.review_limit} reviews/month</span>
                  </li>
                  <li className="flex gap-3">
                    <CheckCircle2 className="size-4 text-teal shrink-0 mt-0.5" />
                    <span>AI auto-drafted responses</span>
                  </li>
                  <li className="flex gap-3">
                    <CheckCircle2 className="size-4 text-teal shrink-0 mt-0.5" />
                    <span>WhatsApp approval flow</span>
                  </li>
                </ul>

                <button className="mt-8 w-full rounded-xl py-3 text-sm font-medium transition bg-primary text-primary-foreground hover:opacity-90">
                  Subscribe
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Invoice History */}
      <div className="card-soft overflow-hidden">
        <div className="px-6 py-4 border-b border-border">
          <div className="flex items-center justify-between">
            <h3 className="font-serif text-xl">Invoice History</h3>
            <StatusBadge tone="pending">0 Invoices</StatusBadge>
          </div>
        </div>

        {invoices.length === 0 ? (
          <div className="p-8 text-center text-sm text-muted-foreground">
            No invoices generated yet.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[750px] text-sm">
              <thead className="bg-secondary/40 text-xs uppercase tracking-wider text-muted-foreground">
                <tr>
                  <th className="text-left px-6 py-4 font-bold">Invoice</th>
                  <th className="text-left py-4 font-bold">Plan</th>
                  <th className="text-left py-4 font-bold">Amount</th>
                  <th className="text-left py-4 font-bold">Offer</th>
                  <th className="text-left py-4 font-bold">Status</th>
                  <th className="text-left py-4 font-bold">Date</th>
                </tr>
              </thead>
              <tbody />
            </table>
          </div>
        )}
      </div>
    </>
  );
}