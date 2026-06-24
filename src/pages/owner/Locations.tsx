import { PageHeader } from "@/components/dashboard/StatCard";
import { StatusBadge, autoTone } from "@/components/dashboard/StatusBadge";
import { mockLocations } from "@/lib/mock-data";
import { Plus, RefreshCw, MapPin, MessageCircle, Settings2, BarChart3 } from "lucide-react";

export default function Locations() {
  return (
    <>
      <PageHeader title="Locations" subtitle="All your Google Business Profile outlets in one place."
        actions={
          <>
            <button className="rounded-full border border-border px-4 py-2 text-sm font-medium inline-flex items-center gap-2"><RefreshCw className="size-3.5" /> Sync all</button>
            <button className="rounded-full bg-primary text-primary-foreground px-4 py-2 text-sm font-medium inline-flex items-center gap-2"><Plus className="size-3.5" /> Add Google Location</button>
          </>
        } />
      <div className="grid md:grid-cols-2 gap-4">
        {mockLocations.map(l => (
          <div key={l.id} className="card-soft p-6">
            <div className="flex justify-between items-start mb-4">
              <div>
                <div className="flex items-center gap-2">
                  <MapPin className="size-4 text-bloom" />
                  <h3 className="font-serif text-xl">{l.name}</h3>
                </div>
                <p className="text-xs text-muted-foreground mt-1">{l.address} · {l.city}, {l.country}</p>
              </div>
              <StatusBadge tone={autoTone(l.status)}>{l.status}</StatusBadge>
            </div>
            <div className="grid grid-cols-4 gap-3 py-4 border-y border-border/60">
              <Stat label="Rating" value={l.rating.toFixed(1)} />
              <Stat label="Reviews" value={l.totalReviews} />
              <Stat label="Pending" value={l.pendingReplies} />
              <Stat label="Negative" value={l.negativeReviews} />
            </div>
            <div className="mt-4 flex items-center justify-between text-xs">
              <div className="space-y-1">
                <div className="flex items-center gap-2"><span className="text-muted-foreground">Mode:</span><StatusBadge tone="bloom">{l.autoReplyMode}</StatusBadge></div>
                <div className="flex items-center gap-2 text-muted-foreground"><MessageCircle className="size-3" /> {l.whatsapp}</div>
              </div>
              <div className="flex gap-1">
                <button className="p-2 hover:bg-secondary rounded-md" title="Analytics"><BarChart3 className="size-4" /></button>
                <button className="p-2 hover:bg-secondary rounded-md" title="Configure"><Settings2 className="size-4" /></button>
              </div>
            </div>
          </div>
        ))}
      </div>
    </>
  );
}

function Stat({ label, value }: any) {
  return (
    <div>
      <div className="text-[10px] uppercase tracking-wider text-muted-foreground">{label}</div>
      <div className="font-serif text-xl tabular-nums">{value}</div>
    </div>
  );
}
