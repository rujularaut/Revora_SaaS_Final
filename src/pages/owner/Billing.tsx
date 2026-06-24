import { PageHeader } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { mockPlans } from "@/lib/mock-data";
import { CheckCircle2 } from "lucide-react";

export default function Billing() {
  return (
    <>
      <PageHeader title="Billing & Plans" subtitle="Choose the plan that grows with your business." />

      <div className="grid md:grid-cols-3 gap-4 mb-8">
        {mockPlans.map(p => (
          <div key={p.name} className={`card-soft p-7 relative ${p.highlight ? "ring-2 ring-bloom shadow-glow" : ""}`}>
            {p.highlight && <StatusBadge tone="bloom" className="absolute -top-2 left-7">Most popular</StatusBadge>}
            <h3 className="font-serif text-2xl">{p.name}</h3>
            <div className="mt-4">
              <span className="font-serif text-5xl">₹{p.priceINR}</span>
              <span className="text-muted-foreground text-sm"> /month · ${p.priceUSD}</span>
            </div>
            <ul className="mt-5 space-y-2 text-sm">
              <li className="flex gap-2"><CheckCircle2 className="size-4 text-teal shrink-0 mt-0.5" /> {p.locations} location{p.locations > 1 ? "s" : ""}</li>
              <li className="flex gap-2"><CheckCircle2 className="size-4 text-teal shrink-0 mt-0.5" /> {p.reviewsPerMonth} reviews/month</li>
              {p.features.map(f => (
                <li key={f} className="flex gap-2"><CheckCircle2 className="size-4 text-teal shrink-0 mt-0.5" /> {f}</li>
              ))}
            </ul>
            <button className={`mt-6 w-full rounded-full py-2.5 text-sm font-medium ${p.highlight ? "bg-primary text-primary-foreground" : "border border-border"}`}>
              {p.name === "Growth" ? "Current plan" : "Switch"}
            </button>
          </div>
        ))}
      </div>

      <div className="grid md:grid-cols-3 gap-4 mb-6">
        <div className="card-soft p-5"><div className="text-xs uppercase tracking-wider text-muted-foreground">Pay with</div><div className="mt-2 font-medium">Razorpay (India)</div></div>
        <div className="card-soft p-5"><div className="text-xs uppercase tracking-wider text-muted-foreground">Or</div><div className="mt-2 font-medium">Stripe (International)</div></div>
        <div className="card-soft p-5"><div className="text-xs uppercase tracking-wider text-muted-foreground">Next billing</div><div className="mt-2 font-medium">May 24, 2026</div></div>
      </div>

      <div className="card-soft overflow-hidden">
        <div className="px-6 py-4 border-b border-border"><h3 className="font-serif text-xl">Invoices</h3></div>
        <table className="w-full text-sm">
          <thead className="text-xs uppercase tracking-wider text-muted-foreground bg-secondary/40">
            <tr><th className="text-left px-6 py-3 font-bold">Invoice</th><th className="text-left py-3 font-bold">Plan</th><th className="text-left py-3 font-bold">Amount</th><th className="text-left py-3 font-bold">Offer</th><th className="text-left py-3 font-bold">Status</th><th className="text-left py-3 font-bold">Date</th></tr>
          </thead>
          <tbody>
            {[
              { i: "INV-1042", plan: "Growth", amt: "₹999", offer: "WELCOME50", status: "Paid", date: "Apr 24" },
              { i: "INV-1031", plan: "Growth", amt: "₹999", offer: "—", status: "Paid", date: "Mar 24" },
              { i: "INV-1018", plan: "Starter", amt: "₹499", offer: "FIRSTMONTH99", status: "Paid", date: "Feb 24" },
            ].map(r => (
              <tr key={r.i} className="border-b border-border/50 last:border-0">
                <td className="px-6 py-3 font-mono">{r.i}</td>
                <td>{r.plan}</td>
                <td className="tabular-nums">{r.amt}</td>
                <td className="text-muted-foreground">{r.offer}</td>
                <td><StatusBadge tone="paid">{r.status}</StatusBadge></td>
                <td className="text-muted-foreground">{r.date}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
