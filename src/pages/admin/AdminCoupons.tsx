import { useState, type FormEvent, type ReactNode } from "react";
import { Loader2, Plus, Tag, Trash2, X } from "lucide-react";
import { toast } from "sonner";
import { LoadState } from "@/components/dashboard/LoadState";
import { ConfirmActionDialog } from "@/components/dashboard/ConfirmActionDialog";
import { EmptyState, PageHeader } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { messageOf, useLoad } from "@/hooks/use-load";
import { apiClient } from "@/lib/api";
import { isCustomerPlan } from "@/lib/billing";

interface Coupon {
  id: string;
  code: string;
  /** Made by the server from the rules that the checkout applies. */
  description: string;
  note: string;
  max_uses: number | null;
  max_uses_per_user: number | null;
  uses_count: number;
  status: "active" | "expired" | "used_up" | "off";
}

const STATUS = {
  active: { label: "Active", tone: "active" },
  expired: { label: "Expired", tone: "skipped" },
  used_up: { label: "Used up", tone: "skipped" },
  off: { label: "Switched off", tone: "skipped" },
} as const;

const input = "w-full mt-1.5 px-3.5 py-2.5 rounded-xl bg-secondary/50 border border-border text-sm";

export function AdminCoupons({ compact = false }: { compact?: boolean } = {}) {
  const load = useLoad<Coupon[]>("/admin/coupons");
  const [creating, setCreating] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<Coupon | null>(null);
  const [deleting, setDeleting] = useState(false);

  async function remove() {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      const { status } = await apiClient<{ status: "off" | "deleted" }>(`/admin/coupons/${deleteTarget.id}`, { method: "DELETE" });
      toast.success(`Coupon ${deleteTarget.code} ${status === "off" ? "switched off" : "deleted"}.`);
      setDeleteTarget(null);
      load.reload();
    } catch (err) {
      toast.error(messageOf(err));
    } finally {
      setDeleting(false);
    }
  }

  return (
    <>
      {!compact && (
        <PageHeader
          title="Offers & Coupons"
          subtitle="Discount codes for the checkout. Every rule shown here is applied when a customer pays."
          actions={
            <button onClick={() => setCreating(true)} className="rounded-full bg-primary text-primary-foreground px-4 py-2 text-sm font-medium inline-flex items-center gap-2">
              <Plus className="size-3.5" /> New coupon
            </button>
          }
        />
      )}
      {compact && (
        <div className="flex justify-end mb-4">
          <button onClick={() => setCreating(true)} className="rounded-full bg-primary text-primary-foreground px-4 py-2 text-sm font-medium inline-flex items-center gap-2">
            <Plus className="size-3.5" /> New coupon
          </button>
        </div>
      )}
      <LoadState load={load} loading="Loading coupons...">
        {(coupons) => (
          <>
            {coupons.length === 0 && <EmptyState icon={Tag} title="No coupons" message="Customers pay the prices of the plans." />}
            <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {coupons.map((c) => (
                <div key={c.id} className="card-soft p-5">
                  <div className="flex items-center justify-between">
                    <span className="font-mono font-bold text-lg">{c.code}</span>
                    {c.status !== "off" && (
                      <button onClick={() => setDeleteTarget(c)} aria-label={`Delete coupon ${c.code}`} className="p-1.5 text-muted-foreground hover:text-destructive rounded">
                        <Trash2 className="size-4" />
                      </button>
                    )}
                  </div>
                  <div className="text-sm mt-1">{c.description}</div>
                  <div className="text-xs text-muted-foreground mt-2">
                    Used {c.uses_count}{c.max_uses !== null && ` of ${c.max_uses}`} {c.uses_count === 1 && c.max_uses === null ? "time" : "times"}
                    {c.max_uses_per_user !== null && `, at most ${c.max_uses_per_user} per customer`}
                  </div>
                  {c.note && <div className="text-xs text-muted-foreground mt-1">Internal note: {c.note}</div>}
                  <StatusBadge tone={STATUS[c.status].tone} className="mt-3">{STATUS[c.status].label}</StatusBadge>
                </div>
              ))}
            </div>
          </>
        )}
      </LoadState>
      {creating && <NewCoupon onClose={() => setCreating(false)} onCreated={load.reload} />}
      <ConfirmActionDialog
        open={deleteTarget !== null}
        onOpenChange={(open) => !open && setDeleteTarget(null)}
        title={`Delete coupon ${deleteTarget?.code ?? ""}?`}
        description="If this coupon was used in a checkout, the backend switches it off instead of deleting it. An unused coupon is permanently deleted."
        confirmLabel="Delete coupon"
        pendingLabel="Updating..."
        pending={deleting}
        onConfirm={remove}
      />
    </>
  );
}

function NewCoupon({ onClose, onCreated }: { onClose: () => void; onCreated: () => void }) {
  const plans = useLoad<{ slug: string; name: string }[]>("/admin/plans");
  const [saving, setSaving] = useState(false);
  const [fixed, setFixed] = useState(false);

  async function create(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const text = (name: string) => String(form.get(name) ?? "").trim();
    const number = (name: string) => (text(name) ? Number(text(name)) : null);
    setSaving(true);
    try {
      await apiClient("/admin/coupons", {
        method: "POST",
        data: {
          code: text("code").toUpperCase(),
          discount_type: fixed ? "fixed" : "percent",
          ...(fixed ? { discount_amount_inr: number("value") } : { discount_percent: number("value") }),
          valid_until: text("valid_until") || null,
          max_uses: number("max_uses"),
          max_uses_per_user: number("max_uses_per_user"),
          plan_slugs: form.getAll("plan"),
          first_purchase_only: form.get("first") === "on",
          note: text("note"),
        },
      });
      toast.success("Coupon created.");
      onClose();
      onCreated();
    } catch (err) {
      toast.error(messageOf(err));
      setSaving(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 bg-background/80 backdrop-blur-sm flex items-center justify-center p-4">
      <div role="dialog" aria-modal="true" aria-label="New coupon" className="card-soft p-6 w-full max-w-lg max-h-full overflow-y-auto bg-card border border-border shadow-2xl rounded-2xl relative">
        <button onClick={onClose} aria-label="Close" className="absolute top-4 right-4 text-muted-foreground hover:text-foreground"><X className="size-5" /></button>
        <h3 className="font-serif text-xl">New coupon</h3>
        <p className="text-xs text-muted-foreground mt-1 mb-4">For monthly billing. Annual billing already has its discount.</p>
        <form onSubmit={create} className="grid sm:grid-cols-2 gap-4">
          <Field label="Code"><input name="code" required minLength={3} maxLength={50} pattern="[A-Za-z0-9_\-]+" className={`${input} uppercase font-mono`} /></Field>
          <Field label="Last day (India time)"><input name="valid_until" type="date" className={input} /></Field>
          <Field label="Discount">
            <select value={fixed ? "fixed" : "percent"} onChange={(e) => setFixed(e.target.value === "fixed")} className={input}>
              <option value="percent">Percentage</option>
              <option value="fixed">Fixed amount</option>
            </select>
          </Field>
          <Field label={fixed ? "Rupees off" : "Percent off (1 to 99)"}>
            <input name="value" type="number" required min={1} max={fixed ? 10000000 : 99} step={1} className={input} />
          </Field>
          <Field label="Uses in total"><input name="max_uses" type="number" min={1} placeholder="No limit" className={input} /></Field>
          <Field label="Uses per customer"><input name="max_uses_per_user" type="number" min={1} defaultValue={1} placeholder="No limit" className={input} /></Field>
          <Field label="Internal note"><input name="note" maxLength={100} className={input} /></Field>
          <fieldset className="text-sm">
            <legend className="text-xs font-semibold text-muted-foreground mb-1">Only for these plans (none: all)</legend>
            {(plans.data ?? []).filter(isCustomerPlan).map((p) => (
              <label key={p.slug} className="mr-4 inline-flex items-center gap-1.5"><input type="checkbox" name="plan" value={p.slug} /> {p.name}</label>
            ))}
          </fieldset>
          <label className="text-sm inline-flex items-center gap-1.5"><input type="checkbox" name="first" /> First purchase only</label>
          <div className="sm:col-span-2 flex justify-end gap-2.5 pt-2">
            <button type="button" onClick={onClose} className="px-4 py-2 text-sm rounded-full border border-border hover:bg-secondary">Cancel</button>
            <button type="submit" disabled={saving} className="px-5 py-2 text-sm rounded-full bg-primary text-primary-foreground font-medium flex items-center gap-2 disabled:opacity-50">
              {saving && <Loader2 className="size-4 animate-spin" />} Save coupon
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return <label className="block text-xs font-semibold text-muted-foreground">{label}{children}</label>;
}
