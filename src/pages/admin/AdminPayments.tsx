import { PageHeader } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { adminPayments } from "@/lib/mock-data";

export default function AdminPayments() {
  return (
    <>
      <PageHeader title="Payments" subtitle="All transactions across Razorpay and Stripe." />
      <div className="grid sm:grid-cols-4 gap-4 mb-6">
        <Stat l="Total revenue" v="₹14.6L" />
        <Stat l="MRR" v="₹5.99L" />
        <Stat l="ARR" v="₹71.8L" />
        <Stat l="Failed" v="12" />
      </div>
      <div className="card-soft overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm min-w-[900px]">
            <thead className="text-[11px] uppercase tracking-wider text-muted-foreground bg-secondary/40">
              <tr>{["Customer", "Business", "Plan", "Amount", "Provider", "Offer", "Status", "Date", "Next"].map(h => <th key={h} className="text-left px-4 py-3 font-bold">{h}</th>)}</tr>
            </thead>
            <tbody>
              {adminPayments.map(p => (
                <tr key={p.id} className="border-b border-border/50 last:border-0 hover:bg-secondary/30">
                  <td className="px-4 py-3 font-medium">{p.customer}</td>
                  <td className="px-4 py-3 text-muted-foreground">{p.business}</td>
                  <td className="px-4 py-3">{p.plan}</td>
                  <td className="px-4 py-3 tabular-nums">{p.currency === "INR" ? "₹" : "$"}{p.amount}</td>
                  <td className="px-4 py-3"><StatusBadge tone="bloom">{p.provider}</StatusBadge></td>
                  <td className="px-4 py-3 text-muted-foreground">{p.offer}</td>
                  <td className="px-4 py-3"><StatusBadge tone={p.status.toLowerCase() as any}>{p.status}</StatusBadge></td>
                  <td className="px-4 py-3 text-muted-foreground">{p.date}</td>
                  <td className="px-4 py-3 text-muted-foreground">{p.next}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </>
  );
}
function Stat({ l, v }: any) {
  return <div className="card-soft p-5"><div className="text-xs uppercase tracking-wider text-muted-foreground">{l}</div><div className="font-serif text-3xl mt-2 tabular-nums">{v}</div></div>;
}
