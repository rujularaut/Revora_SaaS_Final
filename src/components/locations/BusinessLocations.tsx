import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { LoadError } from "@/components/dashboard/LoadState";
import { StatusBadge, autoTone } from "@/components/dashboard/StatusBadge";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { ConfirmActionDialog } from "@/components/dashboard/ConfirmActionDialog";
import { apiClient } from "@/lib/api";
import { COUNTRIES, getCountryByName } from "@/lib/countries";
import { formatMetric, UNAVAILABLE, type Metric } from "@/lib/metrics";
import { messageOf } from "@/hooks/use-load";
import { toast } from "sonner";
import { Plus, MapPin, MessageCircle, Settings2, Trash2, Loader2, ArrowRight } from "lucide-react";

interface LocationItem {
  id: number;
  name: string;
  address: string;
  city: string;
  country: string;
  rating: Metric;
  total_reviews: Metric;
  pending_replies: Metric;
  negative_reviews: Metric;
  auto_reply_mode: string;
  whatsapp: string | null;
  status: string;
  /** False: paused, because the plan covers fewer locations. */
  in_plan: boolean;
}

export default function BusinessLocations({ refreshKey = 0 }: { refreshKey?: number } = {}) {
  const [locations, setLocations] = useState<LocationItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [openAdd, setOpenAdd] = useState(false);
  const [saving, setSaving] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<LocationItem | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [editingLocation, setEditingLocation] = useState<LocationItem | null>(null);
  const navigate = useNavigate();

  const [form, setForm] = useState({
    name: "",
    address: "",
    city: "",
    country: "India",
    auto_reply_mode: "Safe",
    whatsapp: "",
  });

  const fetchLocations = useCallback(async () => {
    try {
      setLoading(true);
      const data = await apiClient<LocationItem[]>("/locations");
      setLocations(data);
      setLoadError(null);
    } catch (err) {
      setLoadError(messageOf(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchLocations();
  }, [fetchLocations, refreshKey]);

  const handleCountryChange = (countryName: string) => {
    const config = getCountryByName(countryName);
    setForm((prev) => ({
      ...prev,
      country: countryName,
      whatsapp: prev.whatsapp ? prev.whatsapp : `${config.dialCode} `,
    }));
  };

  const handleAddLocation = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.name.trim() || !form.address.trim() || !form.city.trim()) {
      toast.error("Please fill in location name, address, and city.");
      return;
    }

    setSaving(true);
    try {
      const created = await apiClient<LocationItem>("/locations", {
        method: "POST",
        data: form,
      });
      setLocations((prev) => [...prev, created]);
      toast.success(`Location "${created.name}" added successfully!`);
      setOpenAdd(false);
      setForm({
        name: "",
        address: "",
        city: "",
        country: "India",
        auto_reply_mode: "Safe",
        whatsapp: "",
      });
    } catch (err) {
      toast.error(messageOf(err));
    } finally {
      setSaving(false);
    }
  };

  const openEdit = (location: LocationItem) => {
    setEditingLocation(location);
    setForm({
      name: location.name,
      address: location.address,
      city: location.city,
      country: location.country || "India",
      auto_reply_mode: location.auto_reply_mode,
      whatsapp: location.whatsapp || "",
    });
  };

  const handleEditLocation = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingLocation || !form.name.trim() || !form.address.trim() || !form.city.trim()) {
      toast.error("Please fill in location name, address, and city.");
      return;
    }

    setSaving(true);
    try {
      const updated = await apiClient<LocationItem>(`/locations/${editingLocation.id}`, {
        method: "PUT",
        data: form,
      });
      setLocations((prev) => prev.map((location) => (location.id === updated.id ? updated : location)));
      toast.success(`Location "${updated.name}" updated successfully!`);
      setEditingLocation(null);
      setForm({ name: "", address: "", city: "", country: "India", auto_reply_mode: "Safe", whatsapp: "" });
    } catch (err) {
      toast.error(messageOf(err));
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await apiClient(`/locations/${deleteTarget.id}`, { method: "DELETE" });
      setLocations((prev) => prev.filter((l) => l.id !== deleteTarget.id));
      toast.success("Location deleted.");
      setDeleteTarget(null);
    } catch (err) {
      toast.error(messageOf(err));
    } finally {
      setDeleting(false);
    }
  };

  return (
    <>
      <section aria-labelledby="business-locations-heading" className="mt-6">
        <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 id="business-locations-heading" className="font-serif text-xl">Business locations</h2>
            <p className="text-sm text-muted-foreground mt-1">Your outlets and how their reviews are handled.</p>
          </div>
          <button
            onClick={() => setOpenAdd(true)}
            className="rounded-full bg-primary text-primary-foreground px-4 py-2 text-xs font-medium inline-flex items-center gap-1.5 hover:opacity-90 transition shadow-xs"
          >
            <Plus className="size-3.5" /> Add Location
          </button>
        </div>
        {loading ? (
          <div className="flex items-center justify-center p-16 text-muted-foreground gap-2">
            <Loader2 className="size-5 animate-spin" />
            <span>Loading locations...</span>
          </div>
        ) : loadError ? (
          <LoadError message={loadError} onRetry={fetchLocations} />
        ) : locations.length === 0 ? (
          <div className="card-soft p-12 text-center text-muted-foreground space-y-3">
            <MapPin className="size-8 mx-auto text-primary/40" />
            <p className="text-sm font-medium">No business locations added yet.</p>
            <button
              onClick={() => setOpenAdd(true)}
              className="rounded-full bg-primary text-primary-foreground px-5 py-2 text-xs font-medium inline-flex items-center gap-1.5"
            >
              <Plus className="size-3.5" /> Add First Location
            </button>
          </div>
        ) : (
          <div className="grid md:grid-cols-2 gap-5">
            {locations.map((l) => (
              <div key={l.id} className="card-soft p-6 transition hover:shadow-md border border-border/80 flex flex-col justify-between">
                <div>
                  <div className="flex justify-between items-start mb-4">
                    <div>
                      <div className="flex items-center gap-2">
                        <MapPin className="size-4 text-primary shrink-0" />
                        <h3 className="font-serif text-xl font-semibold">{l.name}</h3>
                      </div>
                      <p className="text-xs text-muted-foreground mt-1">
                        {l.address} · {l.city}, {l.country || "India"}
                      </p>
                    </div>
                    <div className="flex gap-1.5">
                      {l.in_plan === false && <StatusBadge tone="skipped">Paused</StatusBadge>}
                      <StatusBadge tone={autoTone(l.status)}>{l.status}</StatusBadge>
                    </div>
                  </div>

                  <div className="grid grid-cols-4 gap-3 py-4 border-y border-border/60">
                    <Stat label="Rating" value={l.rating == null ? "—" : `${l.rating.toFixed(1)}★`} />
                    <Stat label="Reviews" value={formatMetric(l.total_reviews)} />
                    <Stat label="Pending" value={formatMetric(l.pending_replies)} />
                    <Stat label="Negative" value={formatMetric(l.negative_reviews)} isNegative={!!l.negative_reviews} />
                  </div>
                  {l.in_plan === false && (
                    <p className="mt-2 text-[11px] text-muted-foreground">
                      Your plan covers fewer locations. This one can be seen and deleted, but not used until you choose a larger plan or
                      delete another location.
                    </p>
                  )}
                  {l.total_reviews == null && (
                    <p className="mt-2 text-[11px] text-muted-foreground">{UNAVAILABLE} for locations linked to Google.</p>
                  )}
                </div>

                <div className="mt-5 flex items-center justify-between text-xs pt-2">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className="text-muted-foreground">Mode:</span>
                      <StatusBadge tone="bloom">{l.auto_reply_mode || "Safe"}</StatusBadge>
                    </div>
                    {l.whatsapp && (
                      <div className="flex items-center gap-1.5 text-muted-foreground text-[11px]">
                        <MessageCircle className="size-3 text-emerald-500" /> {l.whatsapp}
                      </div>
                    )}
                  </div>

                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => navigate(`/app/reviews?location_id=${l.id}`)}
                      className="rounded-full border border-border px-3 py-1.5 text-[11px] font-medium hover:bg-muted transition flex items-center gap-1"
                    >
                      View Reviews <ArrowRight className="size-3" />
                    </button>
                    <button
                      onClick={() => openEdit(l)}
                      className="p-1.5 hover:bg-muted text-muted-foreground rounded-lg transition"
                      title="Edit location"
                    >
                      <Settings2 className="size-4" />
                    </button>
                    <button
                      onClick={() => setDeleteTarget(l)}
                      aria-label={`Delete ${l.name}`}
                      className="p-1.5 hover:bg-destructive/10 text-muted-foreground hover:text-destructive rounded-lg transition"
                      title="Delete location"
                    >
                      <Trash2 className="size-4" />
                    </button>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Add Location Modal */}
      <Dialog open={openAdd} onOpenChange={setOpenAdd}>
        <DialogContent className="max-w-md rounded-3xl p-6">
          <DialogHeader>
            <DialogTitle className="font-serif text-2xl">Add Outlet Location</DialogTitle>
          </DialogHeader>

          <form onSubmit={handleAddLocation} className="space-y-4 mt-2">
            <div>
              <label className="text-xs font-semibold text-muted-foreground">Branch / Outlet Name *</label>
              <input
                type="text"
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                placeholder="e.g. Glow Salon — Bandra West"
                className="mt-1 w-full rounded-xl border border-input bg-background px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-primary"
                required
              />
            </div>

            <div>
              <label className="text-xs font-semibold text-muted-foreground">Street Address *</label>
              <input
                type="text"
                value={form.address}
                onChange={(e) => setForm({ ...form, address: e.target.value })}
                placeholder="e.g. Linking Road, Bandra West"
                className="mt-1 w-full rounded-xl border border-input bg-background px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-primary"
                required
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-xs font-semibold text-muted-foreground">City *</label>
                <input
                  type="text"
                  value={form.city}
                  onChange={(e) => setForm({ ...form, city: e.target.value })}
                  placeholder="Mumbai"
                  className="mt-1 w-full rounded-xl border border-input bg-background px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-primary"
                  required
                />
              </div>

              <div>
                <label className="text-xs font-semibold text-muted-foreground">Country</label>
                <select
                  value={form.country}
                  onChange={(e) => handleCountryChange(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-input bg-background px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-primary"
                >
                  {COUNTRIES.map((c) => (
                    <option key={c.code} value={c.name}>
                      {c.flag} {c.name}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div>
              <label className="text-xs font-semibold text-muted-foreground">Approval</label>
              <select
                value={form.auto_reply_mode}
                onChange={(e) => setForm({ ...form, auto_reply_mode: e.target.value })}
                className="mt-1 w-full rounded-xl border border-input bg-background px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-primary"
              >
                <option value="Safe">Safe Mode (Manual Approval Required)</option>
                <option value="Auto">Auto: approve drafts for manually added 4-5★ reviews (nothing is published)</option>
              </select>
            </div>

            <div>
              <label className="text-xs font-semibold text-muted-foreground">WhatsApp Phone for Approvals</label>
              <input
                type="text"
                value={form.whatsapp}
                onChange={(e) => setForm({ ...form, whatsapp: e.target.value })}
                placeholder="+91 98765 43210"
                className="mt-1 w-full rounded-xl border border-input bg-background px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-primary"
              />
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setOpenAdd(false)}
                className="rounded-full border border-border px-4 py-2 text-xs font-medium hover:bg-muted"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={saving}
                className="rounded-full bg-primary text-primary-foreground px-5 py-2 text-xs font-semibold flex items-center gap-2 hover:opacity-90 disabled:opacity-50"
              >
                {saving && <Loader2 className="size-3.5 animate-spin" />}
                {saving ? "Adding..." : "Save Location"}
              </button>
            </div>
          </form>
        </DialogContent>
      </Dialog>

      {/* Edit Location Modal */}
      <Dialog open={!!editingLocation} onOpenChange={(open) => !open && setEditingLocation(null)}>
        <DialogContent className="max-w-md rounded-3xl p-6">
          <DialogHeader>
            <DialogTitle className="font-serif text-2xl">Edit Outlet Location</DialogTitle>
          </DialogHeader>
          <form onSubmit={handleEditLocation} className="space-y-4 mt-2">
            <div>
              <label className="text-xs font-semibold text-muted-foreground">Branch / Outlet Name *</label>
              <input
                type="text"
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                className="mt-1 w-full rounded-xl border border-input bg-background px-3 py-2 text-xs"
                required
              />
            </div>
            <div>
              <label className="text-xs font-semibold text-muted-foreground">Street Address *</label>
              <input
                type="text"
                value={form.address}
                onChange={(e) => setForm({ ...form, address: e.target.value })}
                className="mt-1 w-full rounded-xl border border-input bg-background px-3 py-2 text-xs"
                required
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-xs font-semibold text-muted-foreground">City *</label>
                <input
                  type="text"
                  value={form.city}
                  onChange={(e) => setForm({ ...form, city: e.target.value })}
                  className="mt-1 w-full rounded-xl border border-input bg-background px-3 py-2 text-xs"
                  required
                />
              </div>
              <div>
                <label className="text-xs font-semibold text-muted-foreground">Country</label>
                <select
                  value={form.country}
                  onChange={(e) => setForm({ ...form, country: e.target.value })}
                  className="mt-1 w-full rounded-xl border border-input bg-background px-3 py-2 text-xs"
                >
                  {COUNTRIES.map((c) => (
                    <option key={c.code} value={c.name}>
                      {c.flag} {c.name}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <div>
              <label className="text-xs font-semibold text-muted-foreground">Approval</label>
              <select
                value={form.auto_reply_mode}
                onChange={(e) => setForm({ ...form, auto_reply_mode: e.target.value })}
                className="mt-1 w-full rounded-xl border border-input bg-background px-3 py-2 text-xs"
              >
                <option value="Safe">Safe Mode (Manual Approval Required)</option>
                <option value="Auto">Auto: approve drafts for manually added 4-5★ reviews (nothing is published)</option>
              </select>
            </div>
            <div>
              <label className="text-xs font-semibold text-muted-foreground">WhatsApp Phone for Approvals</label>
              <input
                type="text"
                value={form.whatsapp}
                onChange={(e) => setForm({ ...form, whatsapp: e.target.value })}
                className="mt-1 w-full rounded-xl border border-input bg-background px-3 py-2 text-xs"
              />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setEditingLocation(null)}
                className="rounded-full border border-border px-4 py-2 text-xs font-medium hover:bg-muted"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={saving}
                className="rounded-full bg-primary text-primary-foreground px-5 py-2 text-xs font-semibold flex items-center gap-2 hover:opacity-90 disabled:opacity-50"
              >
                {saving && <Loader2 className="size-3.5 animate-spin" />}
                {saving ? "Saving..." : "Save Changes"}
              </button>
            </div>
          </form>
        </DialogContent>
      </Dialog>
      <ConfirmActionDialog
        open={deleteTarget !== null}
        onOpenChange={(open) => !open && setDeleteTarget(null)}
        title={`Delete ${deleteTarget?.name ?? "this location"}?`}
        description="This permanently deletes the location, its reviews, and its Google profile link from TickReply. This cannot be undone."
        confirmLabel="Delete location"
        pendingLabel="Deleting..."
        pending={deleting}
        onConfirm={handleDelete}
      />
    </>
  );
}

function Stat({ label, value, isNegative }: { label: string; value: string; isNegative?: boolean }) {
  return (
    <div>
      <div className="text-[10px] uppercase tracking-wider text-muted-foreground font-medium">{label}</div>
      <div className={`font-serif text-lg font-semibold tabular-nums mt-0.5 ${isNegative ? "text-destructive" : "text-foreground"}`}>
        {value}
      </div>
    </div>
  );
}
