import { useEffect, useState } from "react";
import { PageHeader } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { CheckCircle2, Loader2 } from "lucide-react";
import { apiClient } from "@/lib/api";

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

export default function Billing() {
  const [plans, setPlans] = useState<PlanItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function loadPlans() {
      try {
        const res = await apiClient<PlanItem[]>("/admin/plans");
        setPlans(res);
      } catch (err) {
        console.error("Failed to load plans:", err);
      } finally {
        setLoading(false);
      }
    }

    loadPlans();
  }, []);

  const currentPlan = plans[0] || null;

  return (
    <>
      <PageHeader
        title="Billing & Plans"
        subtitle="Manage your subscription, billing details, and invoices."
      />

      <div className="grid md:grid-cols-4 gap-4 mb-8">
        <div className="card-soft p-5">
          <div className="text-xs uppercase tracking-wider text-muted-foreground">Current Plan</div>
          <div className="mt-2 text-xl font-semibold">{currentPlan?.name || "—"}</div>
          <div className="text-sm text-muted-foreground mt-1">{currentPlan ? "Active subscription" : "No plan assigned yet"}</div>
        </div>

        <div className="card-soft p-5">
          <div className="text-xs uppercase tracking-wider text-muted-foreground">Payment Method</div>
          <div className="mt-2 font-medium">Razorpay</div>
        </div>

        <div className="card-soft p-5">
          <div className="text-xs uppercase tracking-wider text-muted-foreground">Next Billing</div>
          <div className="mt-2 font-medium">Based on active plan</div>
        </div>

        <div className="card-soft p-5">
          <div className="text-xs uppercase tracking-wider text-muted-foreground">Subscription Status</div>
          <div className="mt-3"><StatusBadge tone="paid">{currentPlan ? "Active" : "Pending"}</StatusBadge></div>
        </div>
      </div>

      <div className="max-w-5xl mx-auto mb-10">
        {loading ? (
          <div className="flex items-center justify-center p-12 text-muted-foreground">
            <Loader2 className="size-5 animate-spin mr-2" /> Loading plans...
          </div>
        ) : (
          <div className="grid lg:grid-cols-2 gap-8 items-stretch">
            {plans.length === 0 ? (
              <div className="col-span-2 card-soft p-8 text-center text-muted-foreground">No plans available yet.</div>
            ) : (
              plans.map((p) => (
                <div
                  key={p.id}
                  className={`h-full flex flex-col relative overflow-hidden rounded-3xl border bg-card p-8 transition-all duration-300 ${
                    p.name === "Growth" ? "ring-2 ring-bloom shadow-glow bg-bloom/5" : "hover:shadow-xl"
                  }`}
                >
                  {p.name === "Growth" && (
                    <StatusBadge tone="bloom" className="absolute top-4 right-4">Most Popular</StatusBadge>
                  )}

                  <h3 className="font-serif text-2xl">{p.name}</h3>

                  <div className="mt-6 flex items-end gap-2">
                    <span className="font-serif text-5xl font-bold">₹{p.price_inr}</span>
                    <span className="text-muted-foreground pb-1">/month</span>
                  </div>

                  <div className="text-sm text-muted-foreground mt-1">≈ ${p.price_usd} USD</div>
                  <div className="mt-6 h-px bg-border" />

                  <ul className="mt-6 space-y-3 text-sm flex-1">
                    <li className="flex gap-3"><CheckCircle2 className="size-4 text-teal shrink-0 mt-0.5" /><span>{p.locations_limit} location{p.locations_limit > 1 ? "s" : ""}</span></li>
                    <li className="flex gap-3"><CheckCircle2 className="size-4 text-teal shrink-0 mt-0.5" /><span>{p.reviews_limit} reviews/month</span></li>
                    {p.features.map((f) => (
                      <li key={f} className="flex gap-3"><CheckCircle2 className="size-4 text-teal shrink-0 mt-0.5" /><span>{f}</span></li>
                    ))}
                  </ul>

                  <button
                    className={`mt-8 w-full rounded-xl py-3 text-sm font-medium transition ${
                      p.name === "Growth" ? "bg-secondary text-secondary-foreground cursor-default" : "bg-primary text-primary-foreground hover:opacity-90"
                    }`}
                  >
                    {p.name === "Growth" ? "Current Plan" : "Upgrade"}
                  </button>
                </div>
              ))
            )}
          </div>
        )}
      </div>
    </>
  );
}