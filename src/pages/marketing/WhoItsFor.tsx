import { UtensilsCrossed, Scissors, Stethoscope, Dumbbell, GraduationCap, Hotel, Store, Briefcase } from "lucide-react";
import usePageMeta from "@/hooks/usePageMeta";

const segments = [
  { i: UtensilsCrossed, t: "Restaurants", d: "Food quality, wait times, ambience — handled with grace." },
  { i: Scissors, t: "Salons", d: "Stylist mentions, service quality, repeat clientele." },
  { i: Stethoscope, t: "Clinics", d: "HIPAA-aware tone for sensitive patient feedback." },
  { i: Dumbbell, t: "Gyms", d: "Trainer reviews, equipment feedback, member retention." },
  { i: GraduationCap, t: "Coaching Classes", d: "Parent reviews, results, faculty appreciation." },
  { i: Hotel, t: "Hotels", d: "Stay experience, housekeeping, concierge highlights." },
  { i: Store, t: "Local Stores", d: "Product quality, staff helpfulness, return policies." },
  { i: Briefcase, t: "Service Businesses", d: "Plumbers, electricians, photographers — anyone with reviews." },
];

export default function WhoItsFor() {
  usePageMeta(
    "Who it's for | TickReply",
    "TickReply is built for restaurants, salons, clinics, gyms, coaching classes, hotels, local stores, and service businesses.",
  );

  return (
    <section className="container py-24">
      <div className="text-center max-w-2xl mx-auto mb-16">
        <span className="eyebrow">Built for</span>
        <h1 className="editorial-h1 mt-3">Loved by <span className="italic">small businesses</span> everywhere</h1>
      </div>
      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-5">
        {segments.map((s, i) => (
          <div key={i} className="card-soft p-7 text-center">
            <div className="size-12 mx-auto rounded-xl bg-bloom-soft text-bloom grid place-items-center mb-4"><s.i className="size-6" /></div>
            <h3 className="font-semibold">{s.t}</h3>
            <p className="text-sm text-muted-foreground mt-2 leading-relaxed">{s.d}</p>
          </div>
        ))}
      </div>
    </section>
  );
}
