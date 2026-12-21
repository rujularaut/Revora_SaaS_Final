import { useState } from "react";
import { toast } from "sonner";
import { LocationChoice } from "@/components/billing/LocationChoice";
import { messageOf, useLoad } from "@/hooks/use-load";
import { apiClient } from "@/lib/api";
import { formatDay, type OwnLocation, type Subscription } from "@/lib/billing";

/** For a paid period that begins later: the choice can be changed until then. */
export function UpcomingLocations({ period, onSaved }: { period: Subscription["choices"][number]; onSaved: () => void }) {
  const locations = useLoad<OwnLocation[]>("/locations");
  const [chosen, setChosen] = useState(period.location_ids);
  const [saving, setSaving] = useState(false);

  const save = async () => {
    setSaving(true);
    try {
      await apiClient(`/billing/invoices/${period.invoice_id}/locations`, { method: "PUT", data: { location_ids: chosen } });
      toast.success("Your choice is saved.");
      onSaved();
    } catch (err) {
      toast.error(messageOf(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <section aria-label={`Locations for ${period.plan_name}`} className="card-soft p-5 mb-4 space-y-3">
      <p className="text-sm">
        From {formatDay(period.starts_at)} your {period.plan_name} plan covers {period.limit} {period.limit === 1 ? "location" : "locations"}.
        The others pause; nothing is deleted. You can change this choice until then. After that it is fixed for the paid period.
      </p>
      {locations.error && (
        <p role="alert" className="text-xs text-destructive">
          {locations.error} <button onClick={locations.reload} className="underline">Try again</button>
        </p>
      )}
      {locations.data && (
        <>
          <LocationChoice locations={locations.data} limit={period.limit} chosen={chosen} onChange={setChosen} />
          <button
            onClick={save}
            disabled={saving || chosen.length !== period.limit}
            className="rounded-full bg-secondary px-4 py-2 text-xs font-medium disabled:opacity-50"
          >
            Save choice
          </button>
        </>
      )}
    </section>
  );
}
