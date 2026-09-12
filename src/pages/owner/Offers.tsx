import { useEffect, useState } from "react";
import { PageHeader } from "@/components/dashboard/StatCard";
import { Tag, Loader2 } from "lucide-react";
import { apiClient } from "@/lib/api";

interface CouponItem {
  id: string;
  code: string;
  discount_text: string;
  discount_percent: number;
  valid_till: string;
  uses_count: number;
  is_active: boolean;
}

export default function Offers() {
  const [offers, setOffers] = useState<CouponItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function loadOffers() {
      try {
        const res = await apiClient<CouponItem[]>("/admin/coupons");
        setOffers(res);
      } catch (err) {
        console.error("Failed to load offers:", err);
      } finally {
        setLoading(false);
      }
    }

    loadOffers();
  }, []);

  return (
    <>
      <PageHeader title="Offers" subtitle="Available promotional codes for your account." />
      {loading ? (
        <div className="flex items-center justify-center p-12 text-muted-foreground">
          <Loader2 className="size-5 animate-spin mr-2" /> Loading offers...
        </div>
      ) : (
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {offers.length === 0 ? (
            <div className="col-span-full card-soft p-8 text-center text-muted-foreground">No active offers available right now.</div>
          ) : (
            offers.map((o) => (
              <div key={o.id || o.code} className="card-soft p-6 relative overflow-hidden">
                <div className="absolute top-0 right-0 size-24 bg-bloom/10 rounded-bl-full" />
                <Tag className="size-5 text-bloom relative" />
                <div className="mt-3 font-mono text-lg font-bold">{o.code}</div>
                <div className="font-serif text-2xl mt-1">{o.discount_text || `${o.discount_percent}% off`}</div>
                <div className="text-xs text-muted-foreground mt-2">Valid till {o.valid_till} · Used {o.uses_count} times</div>
                <button className="mt-4 rounded-full bg-primary text-primary-foreground px-5 py-2 text-sm font-medium">Apply</button>
              </div>
            ))
          )}
        </div>
      )}
    </>
  );
}
