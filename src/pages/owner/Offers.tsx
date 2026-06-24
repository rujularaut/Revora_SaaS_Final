import { PageHeader } from "@/components/dashboard/StatCard";
import { mockOffers } from "@/lib/mock-data";
import { Tag } from "lucide-react";

export default function Offers() {
  return (
    <>
      <PageHeader title="Offers" subtitle="Available promotional codes for your account." />
      <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {mockOffers.map(o => (
          <div key={o.code} className="card-soft p-6 relative overflow-hidden">
            <div className="absolute top-0 right-0 size-24 bg-bloom/10 rounded-bl-full" />
            <Tag className="size-5 text-bloom relative" />
            <div className="mt-3 font-mono text-lg font-bold">{o.code}</div>
            <div className="font-serif text-2xl mt-1">{o.discount}</div>
            <div className="text-xs text-muted-foreground mt-2">Valid till {o.validTill} · {o.plan}</div>
            <button className="mt-4 rounded-full bg-primary text-primary-foreground px-5 py-2 text-sm font-medium">Apply</button>
          </div>
        ))}
      </div>
    </>
  );
}
