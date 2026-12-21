import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Tag, Loader2, Copy, Check, Sparkles } from "lucide-react";
import { apiClient } from "@/lib/api";
import { messageOf } from "@/hooks/use-load";
import { toast } from "sonner";

export interface OfferItem {
  id: number;
  title: string;
  description: string;
  discount: string;
  code: string;
  valid_until: string;
  platform: string;
  is_active: boolean;
  business_id: number;
}

/**
 * Read-only list of the business's currently active promo campaigns, reused inside Billing.
 * These are marketing offers (GET /offers), NOT the checkout coupons of
 * POST /billing/quote — so they are intentionally display/copy only.
 */
export default function AvailableOffers() {
  const [offers, setOffers] = useState<OfferItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [copiedCode, setCopiedCode] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        setLoading(true);
        const res = await apiClient<OfferItem[]>("/offers");
        if (active) setOffers(res || []);
      } catch (err) {
        if (active) setError(messageOf(err));
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  const handleCopy = (code: string) => {
    navigator.clipboard.writeText(code);
    setCopiedCode(code);
    toast.success(`Promo code "${code}" copied to clipboard!`);
    setTimeout(() => setCopiedCode(null), 2500);
  };

  const availableOffers = offers.filter((o) => o.is_active);

  return (
    <div className="mt-6">
      <div className="flex items-center justify-between gap-3 mb-1">
        <h3 className="font-serif text-lg font-semibold">Your offers</h3>
        {offers.length > 0 && (
          <Link
            to="/app/offers"
            className="text-xs font-medium text-primary hover:underline shrink-0"
          >
            Manage campaigns
          </Link>
        )}
      </div>
      <p className="text-xs text-muted-foreground mb-4">
        Promo codes you saved for your own customers. They are not discounts on TickReply.
      </p>

      {loading ? (
        <div className="flex items-center justify-center py-10 text-muted-foreground">
          <Loader2 className="size-5 animate-spin mr-2" /> Loading offers...
        </div>
      ) : error ? (
        <p role="alert" className="text-xs text-destructive">Could not load your offers. {error}</p>
      ) : availableOffers.length === 0 ? (
        <div className="border border-dashed border-border rounded-3xl py-12 text-center bg-muted/20">
          <div className="w-12 h-12 rounded-full bg-primary/10 text-primary grid place-items-center mx-auto mb-3">
            <Tag className="size-6" />
          </div>
          <p className="font-serif text-base font-semibold">You have not saved any active offers.</p>
        </div>
      ) : (
        <div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-4">
          {availableOffers.map((offer) => (
            <div key={offer.id} className="border border-border rounded-3xl p-5 bg-card space-y-3">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h4 className="font-semibold text-sm">{offer.title}</h4>
                  <p className="text-[11px] text-muted-foreground mt-0.5">Not published</p>
                </div>
                <span className="rounded-full bg-primary/10 text-primary px-2.5 py-1 text-[11px] font-semibold shrink-0">
                  {offer.discount}
                </span>
              </div>

              {offer.description && (
                <p className="text-xs text-muted-foreground leading-relaxed">{offer.description}</p>
              )}

              {offer.valid_until && (
                <div className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
                  <Sparkles className="size-3" />
                  <span>{offer.valid_until}</span>
                </div>
              )}

              <div className="flex items-center justify-between gap-2 pt-1">
                <code className="px-2.5 py-1 rounded-lg border border-dashed border-border bg-muted/40 font-mono text-[11px] uppercase">
                  {offer.code}
                </code>
                <button
                  type="button"
                  onClick={() => handleCopy(offer.code)}
                  className="flex items-center gap-1.5 rounded-full border border-border px-3 py-1 text-[11px] font-semibold hover:bg-muted/50 transition"
                >
                  {copiedCode === offer.code ? (
                    <>
                      <Check className="size-3 text-emerald-500" /> Copied
                    </>
                  ) : (
                    <>
                      <Copy className="size-3" /> Copy
                    </>
                  )}
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}