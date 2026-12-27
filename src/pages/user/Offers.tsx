import { useEffect, useState } from "react";
import { PageHeader } from "@/components/dashboard/StatCard";
import { ConfirmActionDialog } from "@/components/dashboard/ConfirmActionDialog";
import { Tag, Loader2, Copy, Check, Sparkles, Plus, Trash2, ToggleLeft, ToggleRight, X } from "lucide-react";
import { apiClient } from "@/lib/api";
import { toast } from "sonner";
import { messageOf } from "@/hooks/use-load";

interface OfferItem {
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

export default function Offers() {
  const [offers, setOffers] = useState<OfferItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [copiedCode, setCopiedCode] = useState<string | null>(null);
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<OfferItem | null>(null);
  const [deleting, setDeleting] = useState(false);

  const [newTitle, setNewTitle] = useState("");
  const [newDiscount, setNewDiscount] = useState("15% OFF");
  const [newCode, setNewCode] = useState("");
  const [newDesc, setNewDesc] = useState("");

  const fetchOffers = async () => {
    try {
      setLoading(true);
      const res = await apiClient<OfferItem[]>("/offers");
      setOffers(res);
    } catch (err) {
      console.error("Failed to load offers:", err);
      toast.error("Could not fetch promotional offers.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchOffers();
  }, []);

  const handleCopy = (code: string) => {
    navigator.clipboard.writeText(code);
    setCopiedCode(code);
    toast.success(`Promo code "${code}" copied to clipboard!`);
    setTimeout(() => setCopiedCode(null), 2500);
  };

  const handleToggle = async (offer: OfferItem) => {
    try {
      const updated = await apiClient<OfferItem>(`/offers/${offer.id}/toggle`, {
        method: "PATCH",
      });
      setOffers((prev) => prev.map((o) => (o.id === offer.id ? updated : o)));
      toast.success(`Offer "${offer.title}" ${updated.is_active ? "activated" : "deactivated"}.`);
    } catch (err) {
      toast.error("Failed to update offer status.");
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await apiClient(`/offers/${deleteTarget.id}`, { method: "DELETE" });
      setOffers((prev) => prev.filter((o) => o.id !== deleteTarget.id));
      toast.success("Offer campaign deleted.");
      setDeleteTarget(null);
    } catch (err) {
      toast.error(messageOf(err));
    } finally {
      setDeleting(false);
    }
  };

  const handleCreateOffer = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTitle.trim() || !newCode.trim()) {
      toast.error("Please enter a title and coupon code.");
      return;
    }
    try {
      setSubmitting(true);
      const created = await apiClient<OfferItem>("/offers", {
        method: "POST",
        body: JSON.stringify({
          title: newTitle,
          discount: newDiscount,
          code: newCode,
          description: newDesc,
          valid_until: "Valid for 30 days",
          platform: "Not published",
          is_active: true,
        }),
      });
      setOffers((prev) => [created, ...prev]);
      toast.success(`New offer "${created.title}" created successfully!`);
      setIsModalOpen(false);
      setNewTitle("");
      setNewCode("");
      setNewDesc("");
    } catch (err) {
      toast.error("Failed to create offer.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <>
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <PageHeader
          title="Promotions & Customer Offers"
          subtitle="A list of your promo codes. TickReply does not publish them or send them to customers."
        />
        <button
          onClick={() => setIsModalOpen(true)}
          className="rounded-full bg-primary text-primary-foreground px-4 py-2 text-xs font-semibold hover:opacity-90 transition flex items-center gap-1.5 shadow-sm shrink-0"
        >
          <Plus className="size-4" /> Create Offer Campaign
        </button>
      </div>

      {loading ? (
        <div className="flex items-center justify-center p-12 text-muted-foreground">
          <Loader2 className="size-5 animate-spin mr-2" /> Loading active offers...
        </div>
      ) : (
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-5 mt-6">
          {offers.length === 0 ? (
            <div className="col-span-full card-soft p-12 text-center text-muted-foreground">
              <Tag className="size-8 text-muted-foreground/40 mx-auto mb-3" />
              <p className="font-medium text-foreground">No active offers or promotion campaigns</p>
              <p className="text-xs text-muted-foreground mt-1">
                Add a promo code to keep track of it.
              </p>
              <button
                onClick={() => setIsModalOpen(true)}
                className="mt-4 rounded-full bg-primary/10 text-primary hover:bg-primary/20 px-4 py-2 text-xs font-semibold transition inline-flex items-center gap-1.5"
              >
                <Plus className="size-3.5" /> Create First Offer
              </button>
            </div>
          ) : (
            offers.map((o) => (
              <div
                key={o.id}
                className={`card-soft p-6 relative overflow-hidden flex flex-col justify-between border transition shadow-sm ${
                  o.is_active ? "border-border/80 hover:border-primary/40" : "border-border/40 opacity-60"
                }`}
              >
                <div className="absolute top-0 right-0 size-28 bg-primary/5 rounded-bl-full pointer-events-none" />

                <div>
                  <div className="flex items-center justify-between">
                    <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-primary/10 text-primary text-xs font-semibold">
                      <Sparkles className="size-3" /> Not published
                    </div>
                    <div className="flex items-center gap-2">
                      <button
                        onClick={() => handleToggle(o)}
                        className="text-muted-foreground hover:text-foreground transition p-1"
                        title={o.is_active ? "Deactivate Offer" : "Activate Offer"}
                      >
                        {o.is_active ? (
                          <ToggleRight className="size-5 text-emerald-500" />
                        ) : (
                          <ToggleLeft className="size-5" />
                        )}
                      </button>
                      <button
                        onClick={() => setDeleteTarget(o)}
                        aria-label={`Delete offer ${o.title}`}
                        className="text-muted-foreground hover:text-rose-500 transition p-1"
                        title="Delete Offer"
                      >
                        <Trash2 className="size-4" />
                      </button>
                    </div>
                  </div>

                  <div className="mt-4">
                    <h3 className="font-semibold text-base text-foreground leading-snug">{o.title}</h3>
                    <div className="font-mono text-xl font-bold tracking-wide mt-1.5 text-primary flex items-center gap-2">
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

                  <div className="font-serif text-2xl mt-3 font-semibold text-foreground">
                    {o.discount}
                  </div>

                  {o.description && (
                    <p className="text-xs text-muted-foreground mt-2 line-clamp-2">{o.description}</p>
                  )}
                  <div className="text-[11px] text-muted-foreground mt-2 font-mono">
                    {o.valid_until}
                  </div>
                </div>

                <div className="mt-6 pt-4 border-t border-border/60 flex items-center justify-between text-xs">
                  <span className={`font-semibold ${o.is_active ? "text-emerald-500" : "text-amber-500"}`}>
                    ● {o.is_active ? "Active" : "Inactive"}
                  </span>
                  <button
                    onClick={() => handleCopy(o.code)}
                    className="rounded-full border border-border px-3 py-1.5 font-medium hover:bg-muted/50 transition"
                  >
                    {copiedCode === o.code ? "Copied" : "Copy Code"}
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {/* Create Offer Modal */}
      {isModalOpen && (
        <div className="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-background border border-border rounded-2xl p-6 max-w-md w-full shadow-2xl relative animate-in fade-in zoom-in-95">
            <button
              onClick={() => setIsModalOpen(false)}
              className="absolute top-4 right-4 text-muted-foreground hover:text-foreground p-1"
            >
              <X className="size-4" />
            </button>

            <h3 className="text-lg font-bold text-foreground mb-1">Create Promotional Campaign</h3>
            <p className="text-xs text-muted-foreground mb-4">
              Save the details of a discount. Do not offer discounts in exchange for reviews: Google does not allow it.
            </p>

            <form onSubmit={handleCreateOffer} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-foreground mb-1">Campaign Title</label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Weekend Delight Special"
                  value={newTitle}
                  onChange={(e) => setNewTitle(e.target.value)}
                  className="w-full rounded-xl border border-input bg-muted/20 px-3.5 py-2 text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-foreground mb-1">Discount Text</label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. 20% OFF"
                    value={newDiscount}
                    onChange={(e) => setNewDiscount(e.target.value)}
                    className="w-full rounded-xl border border-input bg-muted/20 px-3.5 py-2 text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-foreground mb-1">Promo Code</label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. TICKREPLY20"
                    value={newCode}
                    onChange={(e) => setNewCode(e.target.value.toUpperCase())}
                    className="w-full rounded-xl border border-input bg-muted/20 px-3.5 py-2 text-xs font-mono uppercase text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-foreground mb-1">Description (Optional)</label>
                <textarea
                  rows={2}
                  placeholder="e.g. Valid on orders above ₹500."
                  value={newDesc}
                  onChange={(e) => setNewDesc(e.target.value)}
                  className="w-full rounded-xl border border-input bg-muted/20 px-3.5 py-2 text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
                />
              </div>

              <div className="pt-2 flex items-center justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setIsModalOpen(false)}
                  className="rounded-full border border-border px-4 py-2 text-xs font-semibold hover:bg-muted/50 transition"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="rounded-full bg-primary text-primary-foreground px-5 py-2 text-xs font-semibold hover:opacity-90 transition flex items-center gap-1.5 shadow-sm disabled:opacity-50"
                >
                  {submitting && <Loader2 className="size-3.5 animate-spin" />} Save Offer
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
      <ConfirmActionDialog
        open={deleteTarget !== null}
        onOpenChange={(open) => !open && setDeleteTarget(null)}
        title={`Delete ${deleteTarget?.title ?? "this offer"}?`}
        description={
          deleteTarget
            ? `This permanently deletes the "${deleteTarget.title}" offer campaign and its saved promo code ${deleteTarget.code} from TickReply.`
            : "This permanently deletes the offer campaign from TickReply."
        }
        confirmLabel="Delete offer"
        pendingLabel="Deleting..."
        pending={deleting}
        onConfirm={handleDelete}
      />
    </>
  );
}
