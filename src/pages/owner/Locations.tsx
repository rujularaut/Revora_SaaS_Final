import { PageHeader, EmptyState } from "@/components/dashboard/StatCard";
import { Plus, RefreshCw, MapPin } from "lucide-react";
import { mockLocations } from "@/lib/mock-data";

export default function Locations() {
  return (
    <>
      <PageHeader
        title="Locations"
        subtitle="All your Google Business Profile outlets in one place."
        actions={
          <>
            <button className="rounded-full border border-border px-4 py-2 text-sm font-medium inline-flex items-center gap-2">
              <RefreshCw className="size-3.5" /> Sync all
            </button>
            <button className="rounded-full bg-primary text-primary-foreground px-4 py-2 text-sm font-medium inline-flex items-center gap-2">
              <Plus className="size-3.5" /> Add Google Location
            </button>
          </>
        }
      />
      {mockLocations.length === 0 ? (
        <EmptyState
          icon={MapPin}
          title="No locations connected"
          message="Connect your Google Business Profile account to start importing your locations."
          action={
            <button className="rounded-full bg-primary text-primary-foreground px-5 py-2.5 text-sm font-medium">
              Connect Google Business
            </button>
          }
        />
      ) : null}
    </>
  );
}
