import { PageHeader, EmptyState } from "@/components/dashboard/StatCard";
import { Tag } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { api, ApiCoupon } from "@/lib/api";

export default function Offers() {
  const { data: coupons = [] } = useQuery({
    queryKey: ["offers-coupons"],
    queryFn: api.getAdminCoupons,
    refetchInterval: 5000,
  });

  const activeCoupons = coupons.filter((c: ApiCoupon) => c.is_active);

  return (
    <>
      <PageHeader title="Offers" subtitle="Available promotional codes for your account." />
      {activeCoupons.length === 0 ? (
        <EmptyState
          icon={Tag}
          title="No promotional offers"
          message="Active discount coupons will appear here when available."
        />
      ) : (
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {activeCoupons.map((o: ApiCoupon) => (
            <div key={o.id} className="card-soft p-6 relative overflow-hidden">
              <div className="absolute top-0 right-0 size-24 bg-bloom/10 rounded-bl-full" />
              <Tag className="size-5 text-bloom relative" />
              <div className="mt-3 font-mono text-lg font-bold">{o.code}</div>
              <div className="font-serif text-2xl mt-1">{o.discount_percentage}% off</div>
              <div className="text-xs text-muted-foreground mt-2">
                {o.valid_until ? `Valid till ${new Date(o.valid_until).toLocaleDateString()}` : "Limited time offer"}
              </div>
              <button className="mt-4 rounded-full bg-primary text-primary-foreground px-5 py-2 text-sm font-medium">
                Apply
              </button>
            </div>
          ))}
        </div>
      )}
    </>
  );
}
