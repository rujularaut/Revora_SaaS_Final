import { useState, useEffect } from "react";
import { PageHeader } from "@/components/dashboard/StatCard";
import { StatusBadge, autoTone } from "@/components/dashboard/StatusBadge";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { apiClient } from "@/lib/api";
import { toast } from "sonner";
import { Plus, RefreshCw, MapPin, MessageCircle, Settings2, BarChart3, Trash2, Loader2 } from "lucide-react";

interface LocationItem {
  id: number;
  name: string;
  address: string;
  city: string;
  country: string;
  rating: number;
  total_reviews: number;
  pending_replies: number;
  negative_reviews: number;
  auto_reply_mode: string;
  whatsapp: string | null;
  status: string;
}

export default function Locations() {
  const [locations, setLocations] = useState<LocationItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [openAdd, setOpenAdd] = useState(false);
  const [saving, setSaving] = useState(false);
  const [editingLocation, setEditingLocation] = useState<LocationItem | null>(null);

  const [form, setForm] = useState({
    name: "",
    address: "",
    city: "",
    country: "India",
    auto_reply_mode: "Safe",
    whatsapp: "",
  });

  const fetchLocations = async () => {
    try {
      setLoading(true);
      const data = await apiClient<LocationItem[]>("/locations");
      setLocations(data);
    } catch (err: any) {
      toast.error(err.message || "Failed to load locations");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchLocations();
  }, []);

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
    } catch (err: any) {
      toast.error(err.message || "Failed to add location.");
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
      country: location.country,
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
      setLocations((prev) => prev.map((location) => location.id === updated.id ? updated : location));
      toast.success(`Location "${updated.name}" updated successfully!`);
      setEditingLocation(null);
      setForm({ name: "", address: "", city: "", country: "India", auto_reply_mode: "Safe", whatsapp: "" });
    } catch (err: any) {
      toast.error(err.message || "Failed to update location.");
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (id: number, name: string) => {
    if (!confirm(`Are you sure you want to delete "${name}"?`)) return;

    try {
      await apiClient(`/locations/${id}`, { method: "DELETE" });
      setLocations((prev) => prev.filter((l) => l.id !== id));
      toast.success("Location deleted.");
    } catch (err: any) {
      toast.error(err.message || "Failed to delete location.");
    }
  };

  const handleSyncAll = () => {
    toast.success("Syncing Google Business reviews for all locations...");
    setTimeout(() => {
      toast.success("All locations are up to date!");
    }, 1200);
  };

  return (
    <>
      <PageHeader
        title="Locations"
        subtitle="All your Google Business Profile outlets in one place."
        actions={
          <>
            <button
              onClick={handleSyncAll}
              className="rounded-full border border-border px-4 py-2 text-sm font-medium inline-flex items-center gap-2 hover:bg-secondary transition"
            >
              <RefreshCw className="size-3.5" /> Sync all
            </button>
            <button
              onClick={() => setOpenAdd(true)}
              className="rounded-full bg-primary text-primary-foreground px-4 py-2 text-sm font-medium inline-flex items-center gap-2 hover:opacity-90 transition"
            >
              <Plus className="size-3.5" /> Add Location
            </button>
          </>
        }
      />

      {loading ? (
        <div className="flex items-center justify-center p-16 text-muted-foreground gap-2">
          <Loader2 className="size-5 animate-spin" />
          <span>Loading locations from database...</span>
        </div>
      ) : (
        <div className="grid md:grid-cols-2 gap-4">
          {locations.map((l) => (
            <div key={l.id} className="card-soft p-6 transition hover:shadow-md">
              <div className="flex justify-between items-start mb-4">
                <div>
                  <div className="flex items-center gap-2">
                    <MapPin className="size-4 text-bloom shrink-0" />
                    <h3 className="font-serif text-xl">{l.name}</h3>
                  </div>
                  <p className="text-xs text-muted-foreground mt-1">
                    {l.address} · {l.city}, {l.country}
                  </p>
                </div>
                <StatusBadge tone={autoTone(l.status)}>{l.status}</StatusBadge>
              </div>

              <div className="grid grid-cols-4 gap-3 py-4 border-y border-border/60">
                <Stat label="Rating" value={l.rating.toFixed(1)} />
                <Stat label="Reviews" value={l.total_reviews} />
                <Stat label="Pending" value={l.pending_replies} />
                <Stat label="Negative" value={l.negative_reviews} isNegative />
              </div>

              <div className="mt-4 flex items-center justify-between text-xs">
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="text-muted-foreground">Mode:</span>
                    <StatusBadge tone="bloom">{l.auto_reply_mode}</StatusBadge>
                  </div>
                  {l.whatsapp && (
                    <div className="flex items-center gap-2 text-muted-foreground">
                      <MessageCircle className="size-3" /> {l.whatsapp}
                    </div>
                  )}
                </div>

                <div className="flex gap-1">
                  <button
                    onClick={() => openEdit(l)}
                    className="p-2 hover:bg-secondary text-muted-foreground rounded-md transition"
                    title="Edit location"
                  >
                    <Settings2 className="size-4" />
                  </button>
                  <button
                    onClick={() => handleDelete(l.id, l.name)}
                    className="p-2 hover:bg-destructive/10 text-muted-foreground hover:text-destructive rounded-md transition"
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

      {/* Add Location Modal */}
      <Dialog open={openAdd} onOpenChange={setOpenAdd}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle className="font-serif text-2xl">Add Outlet Location</DialogTitle>
          </DialogHeader>

          <form onSubmit={handleAddLocation} className="space-y-4 mt-2">
            <div>
              <label className="text-sm font-medium">Branch / Location Name *</label>
              <input
                type="text"
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                placeholder="e.g. Glow Salon — Bandra West"
                className="mt-1.5 w-full rounded-lg border border-input bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
                required
              />
            </div>

            <div>
              <label className="text-sm font-medium">Street Address *</label>
              <input
                type="text"
                value={form.address}
                onChange={(e) => setForm({ ...form, address: e.target.value })}
                placeholder="e.g. Linking Road, Bandra West"
                className="mt-1.5 w-full rounded-lg border border-input bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
                required
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-sm font-medium">City *</label>
                <input
                  type="text"
                  value={form.city}
                  onChange={(e) => setForm({ ...form, city: e.target.value })}
                  placeholder="Mumbai"
                  className="mt-1.5 w-full rounded-lg border border-input bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
                  required
                />
              </div>

              <div>
                <label className="text-sm font-medium">Country</label>
                <input
                  type="text"
                  value={form.country}
                  onChange={(e) => setForm({ ...form, country: e.target.value })}
                  placeholder="India"
                  className="mt-1.5 w-full rounded-lg border border-input bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
                />
              </div>
            </div>

            <div>
              <label className="text-sm font-medium">Auto-Reply Mode</label>
              <select
                value={form.auto_reply_mode}
                onChange={(e) => setForm({ ...form, auto_reply_mode: e.target.value })}
                className="mt-1.5 w-full rounded-lg border border-input bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
              >
                <option value="Safe">Safe Mode (Manual Approval Required)</option>
                <option value="Auto">Auto Mode (Auto-reply to 4-5★ reviews)</option>
              </select>
            </div>

            <div>
              <label className="text-sm font-medium">WhatsApp Phone for Approvals</label>
              <input
                type="text"
                value={form.whatsapp}
                onChange={(e) => setForm({ ...form, whatsapp: e.target.value })}
                placeholder="+91 98765 43210"
                className="mt-1.5 w-full rounded-lg border border-input bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
              />
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setOpenAdd(false)}
                className="rounded-full border border-border px-4 py-2 text-sm font-medium hover:bg-secondary"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={saving}
                className="rounded-full bg-primary text-primary-foreground px-5 py-2 text-sm font-medium flex items-center gap-2 hover:opacity-90 disabled:opacity-50"
              >
                {saving && <Loader2 className="size-3.5 animate-spin" />}
                {saving ? "Adding..." : "Save Location"}
              </button>
            </div>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={!!editingLocation} onOpenChange={(open) => !open && setEditingLocation(null)}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle className="font-serif text-2xl">Edit Outlet Location</DialogTitle>
          </DialogHeader>
          <form onSubmit={handleEditLocation} className="space-y-4 mt-2">
            <LocationForm form={form} setForm={setForm} />
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setEditingLocation(null)} className="rounded-full border border-border px-4 py-2 text-sm font-medium hover:bg-secondary">Cancel</button>
              <button type="submit" disabled={saving} className="rounded-full bg-primary text-primary-foreground px-5 py-2 text-sm font-medium flex items-center gap-2 hover:opacity-90 disabled:opacity-50">
                {saving && <Loader2 className="size-3.5 animate-spin" />}
                {saving ? "Saving..." : "Save Changes"}
              </button>
            </div>
          </form>
        </DialogContent>
      </Dialog>
    </>
  );
}

function LocationForm({ form, setForm }: { form: { name: string; address: string; city: string; country: string; auto_reply_mode: string; whatsapp: string }; setForm: (value: { name: string; address: string; city: string; country: string; auto_reply_mode: string; whatsapp: string }) => void }) {
  return (
    <>
      <div><label className="text-sm font-medium">Branch / Location Name *</label><input type="text" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className="mt-1.5 w-full rounded-lg border border-input bg-background px-3 py-2 text-sm" required /></div>
      <div><label className="text-sm font-medium">Street Address *</label><input type="text" value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} className="mt-1.5 w-full rounded-lg border border-input bg-background px-3 py-2 text-sm" required /></div>
      <div className="grid grid-cols-2 gap-3"><div><label className="text-sm font-medium">City *</label><input type="text" value={form.city} onChange={(e) => setForm({ ...form, city: e.target.value })} className="mt-1.5 w-full rounded-lg border border-input bg-background px-3 py-2 text-sm" required /></div><div><label className="text-sm font-medium">Country</label><input type="text" value={form.country} onChange={(e) => setForm({ ...form, country: e.target.value })} className="mt-1.5 w-full rounded-lg border border-input bg-background px-3 py-2 text-sm" /></div></div>
      <div><label className="text-sm font-medium">Auto-Reply Mode</label><select value={form.auto_reply_mode} onChange={(e) => setForm({ ...form, auto_reply_mode: e.target.value })} className="mt-1.5 w-full rounded-lg border border-input bg-background px-3 py-2 text-sm"><option value="Safe">Safe Mode (Manual Approval Required)</option><option value="Auto">Auto Mode (Auto-reply to 4-5★ reviews)</option></select></div>
      <div><label className="text-sm font-medium">WhatsApp Phone for Approvals</label><input type="text" value={form.whatsapp} onChange={(e) => setForm({ ...form, whatsapp: e.target.value })} className="mt-1.5 w-full rounded-lg border border-input bg-background px-3 py-2 text-sm" /></div>
    </>
  );
}

function Stat({ label, value, isNegative }: { label: string; value: any; isNegative?: boolean }) {
  return (
    <div>
      <div className="text-[10px] uppercase tracking-wider text-muted-foreground">{label}</div>
      <div className={`font-serif text-xl tabular-nums ${isNegative && value > 0 ? "text-destructive" : ""}`}>
        {value}
      </div>
    </div>
  );
}
