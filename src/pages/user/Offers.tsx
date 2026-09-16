import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { PageHeader } from "@/components/dashboard/StatCard";
import { Tag, Loader2, Copy, Check, Sparkles, ArrowRight } from "lucide-react";
import { apiClient } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { getCountryByName } from "@/lib/countries";
import { toast } from "sonner";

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
  const [copiedCode, setCopiedCode] = useState<string | null>(null);
  const { user } = useAuth();
  const navigate = useNavigate();

  const userCountry = getCountryByName(user?.country || "India");

  useEffect(() => {
    async function loadOffers() {
      try {
        const res = await apiClient<CouponItem[]>("/coupons");
        setOffers(res);
      } catch (err) {
        console.error("Failed to load offers:", err);
      } finally {
        setLoading(false);
      }
    }

    loadOffers();
  }, []);

  const handleCopy = (code: string) => {
    navigator.clipboard.writeText(code);
    setCopiedCode(code);
    toast.success(`Coupon code "${code}" copied to clipboard!`);
    setTimeout(() => setCopiedCode(null), 2500);
  };

  const handleApply = (code: string) => {
    toast.success(`Applying ${code} to your billing checkout...`);
    navigate(`/app/billing?coupon=${encodeURIComponent(code)}`);
  };

  return (
    <>
      <PageHeader
        title="Promotions & Offers"
        subtitle={`Exclusive discounts and coupon codes available for your business in ${userCountry.name}.`}
      />

      {loading ? (
        <div className="flex items-center justify-center p-12 text-muted-foreground">
          <Loader2 className="size-5 animate-spin mr-2" /> Loading active offers...
        </div>
      ) : (
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-5">
          {offers.length === 0 ? (
            <div className="col-span-full card-soft p-8 text-center text-muted-foreground">
              No active offers available right now. Please check back later!
            </div>
          ) : (
            offers.map((o) => (
              <div
                key={o.id || o.code}
                className="card-soft p-6 relative overflow-hidden flex flex-col justify-between border border-border/80 hover:border-primary/40 transition shadow-sm"
              >
                <div className="absolute top-0 right-0 size-28 bg-primary/5 rounded-bl-full pointer-events-none" />
                
                <div>
                  <div className="flex items-center justify-between">
                    <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-primary/10 text-primary text-xs font-semibold">
                      <Sparkles className="size-3" /> Special Deal
                    </div>
                    <span className="text-xs text-muted-foreground font-mono">
                      {o.uses_count} redeemed
                    </span>
                  </div>

                  <div className="mt-4">
                    <div className="text-xs uppercase tracking-wider text-muted-foreground font-medium">Coupon Code</div>
                    <div className="font-mono text-xl font-bold tracking-wide mt-0.5 text-foreground flex items-center gap-2">
                      {o.code}
                      <button
                        onClick={() => handleCopy(o.code)}
                        className="text-muted-foreground hover:text-foreground transition p-1"
                        title="Copy Code"
                      >
                        {copiedCode === o.code ? <Check className="size-3.5 text-emerald-500" /> : <Copy className="size-3.5" />}
                      </button>
                    </div>
                  </div>

                  <div className="font-serif text-2xl mt-3 font-semibold text-primary">
                    {o.discount_text || `${o.discount_percent}% off`}
                  </div>

                  <div className="text-xs text-muted-foreground mt-2">
                    Valid till {o.valid_till}
                  </div>
                </div>

                <div className="mt-6 pt-4 border-t border-border/60 flex items-center gap-2">
                  <button
                    onClick={() => handleApply(o.code)}
                    className="flex-1 rounded-full bg-primary text-primary-foreground py-2 text-xs font-medium hover:opacity-90 transition flex items-center justify-center gap-1.5 shadow-sm"
                  >
                    Apply in Billing <ArrowRight className="size-3" />
                  </button>
                  <button
                    onClick={() => handleCopy(o.code)}
                    className="rounded-full border border-border px-3 py-2 text-xs font-medium hover:bg-muted/50 transition"
                  >
                    {copiedCode === o.code ? "Copied" : "Copy"}
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      )}
    </>
  );
}
