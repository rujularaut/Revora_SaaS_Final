import { PageHeader } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { mockPlans } from "@/lib/mock-data";
import { CheckCircle2 } from "lucide-react";

export default function Billing() {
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
          <div className="mt-2 text-xl font-semibold">Growth</div>
          <div className="text-sm text-muted-foreground mt-1">
            Active subscription
          </div>
        </div>

        <div className="card-soft p-5">
          <div className="text-xs uppercase tracking-wider text-muted-foreground">
            Payment Method
          </div>
          <div className="mt-2 font-medium">Razorpay</div>
        </div>

        <div className="card-soft p-5">
          <div className="text-xs uppercase tracking-wider text-muted-foreground">
            Next Billing
          </div>
          <div className="mt-2 font-medium">May 24, 2026</div>
        </div>

        <div className="card-soft p-5">
          <div className="text-xs uppercase tracking-wider text-muted-foreground">
            Subscription Status
          </div>

          <div className="mt-3">
            <StatusBadge tone="paid">Active</StatusBadge>
          </div>
        </div>
      </div>

      {/* Plans */}
<div className="max-w-5xl mx-auto mb-10">
  <div className="grid lg:grid-cols-2 gap-8 items-stretch">
    {mockPlans.map((p) => (
      <div
        key={p.name}
        className={`h-full flex flex-col relative overflow-hidden rounded-3xl border bg-card p-8 transition-all duration-300 ${
          p.highlight
            ? "ring-2 ring-bloom shadow-glow bg-bloom/5"
            : "hover:shadow-xl"
        }`}
      >
        {p.highlight && (
          <StatusBadge
            tone="bloom"
            className="absolute top-4 right-4"
          >
            Most Popular
          </StatusBadge>
        )}

        <h3 className="font-serif text-2xl">{p.name}</h3>

        <div className="mt-6 flex items-end gap-2">
          <span className="font-serif text-5xl font-bold">
            ₹{p.priceINR}
          </span>
          <span className="text-muted-foreground pb-1">
            /month
          </span>
        </div>

        <div className="text-sm text-muted-foreground mt-1">
          ≈ ${p.priceUSD} USD
        </div>

        <div className="mt-6 h-px bg-border" />

        <ul className="mt-6 space-y-3 text-sm flex-1">
          <li className="flex gap-3">
            <CheckCircle2 className="size-4 text-teal shrink-0 mt-0.5" />
            <span>
              {p.locations} location
              {p.locations > 1 ? "s" : ""}
            </span>
          </li>

          <li className="flex gap-3">
            <CheckCircle2 className="size-4 text-teal shrink-0 mt-0.5" />
            <span>{p.reviewsPerMonth} reviews/month</span>
          </li>

          {p.features.map((f) => (
            <li key={f} className="flex gap-3">
              <CheckCircle2 className="size-4 text-teal shrink-0 mt-0.5" />
              <span>{f}</span>
            </li>
          ))}
        </ul>

        <button
          className={`mt-8 w-full rounded-xl py-3 text-sm font-medium transition ${
            p.name === "Growth"
              ? "bg-secondary text-secondary-foreground cursor-default"
              : "bg-primary text-primary-foreground hover:opacity-90"
          }`}
        >
          {p.name === "Growth"
            ? "Current Plan"
            : "Upgrade to Pro"}
        </button>
      </div>
    ))}
  </div>
</div>

      {/* Invoice History */}
      <div className="card-soft overflow-hidden">
        <div className="px-6 py-4 border-b border-border">
          <div className="flex items-center justify-between">
            <h3 className="font-serif text-xl">Invoice History</h3>

            <StatusBadge tone="paid">
              2 Paid Invoices
            </StatusBadge>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full min-w-[750px] text-sm">
            <thead className="bg-secondary/40 text-xs uppercase tracking-wider text-muted-foreground">
              <tr>
                <th className="text-left px-6 py-4 font-bold">
                  Invoice
                </th>
                <th className="text-left py-4 font-bold">
                  Plan
                </th>
                <th className="text-left py-4 font-bold">
                  Amount
                </th>
                <th className="text-left py-4 font-bold">
                  Offer
                </th>
                <th className="text-left py-4 font-bold">
                  Status
                </th>
                <th className="text-left py-4 font-bold">
                  Date
                </th>
              </tr>
            </thead>

            <tbody>
              {[
                {
                  i: "INV-1042",
                  plan: "Growth",
                  amt: "₹999",
                  offer: "WELCOME50",
                  status: "Paid",
                  date: "Apr 24, 2026",
                },
                {
                  i: "INV-1031",
                  plan: "Growth",
                  amt: "₹999",
                  offer: "—",
                  status: "Paid",
                  date: "Mar 24, 2026",
                },
              ].map((r) => (
                <tr
                  key={r.i}
                  className="border-b border-border/50 last:border-0 hover:bg-secondary/20 transition"
                >
                  <td className="px-6 py-4 font-mono">
                    {r.i}
                  </td>

                  <td className="font-medium">
                    {r.plan}
                  </td>

                  <td className="tabular-nums font-medium">
                    {r.amt}
                  </td>

                  <td className="text-muted-foreground">
                    {r.offer}
                  </td>

                  <td>
                    <StatusBadge tone="paid">
                      {r.status}
                    </StatusBadge>
                  </td>

                  <td className="text-muted-foreground">
                    {r.date}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </>
  );
}