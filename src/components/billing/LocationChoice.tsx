import type { OwnLocation } from "@/lib/billing";

interface Props {
  locations: OwnLocation[];
  limit: number;
  chosen: number[];
  onChange: (chosen: number[]) => void;
}

/** Which locations keep working on a plan that covers fewer than there are. */
export function LocationChoice({ locations, limit, chosen, onChange }: Props) {
  return (
    <fieldset className="text-xs space-y-1.5">
      <legend className="font-medium text-foreground mb-1.5">
        Locations to keep ({chosen.length} of {limit} chosen)
      </legend>
      {locations.map((l) => {
        const checked = chosen.includes(l.id);
        return (
          <label key={l.id} className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={checked}
              disabled={!checked && chosen.length >= limit}
              onChange={() => onChange(checked ? chosen.filter((id) => id !== l.id) : [...chosen, l.id])}
            />
            {l.name}, {l.city}
          </label>
        );
      })}
    </fieldset>
  );
}
