import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import usePageMeta from "@/hooks/usePageMeta";

const steps = [
  { t: "Connect Google Business Profile", d: "Link via secure OAuth — planned; available after Google API approval." },
  { t: "Pick locations", d: "Single shop or 50 outlets. Multi-location built in." },
  { t: "Choose a tone", d: "Pick a brand voice — warm, formal, premium, or apologetic." },
  { t: "Auto-reply rules", d: "Decide what gets replied automatically vs needs approval." },
  { t: "Add WhatsApp", d: "Add the phone number that should approve replies." },
  { t: "Approve & relax", d: "We message you on every review. YES, EDIT, SKIP — done." },
];

export default function HowItWorks() {
  usePageMeta("How it works | TickReply", "A linear, calm flow designed for busy users — no developer required.");

  return (
    <section className="container py-24">
      <div className="text-center max-w-2xl mx-auto mb-16">
        <span className="eyebrow">How it works</span>
        <h1 className="editorial-h1 mt-3">From setup to <span className="italic">reply</span> in minutes</h1>
        <p className="mt-5 text-muted-foreground">A linear, calm flow designed for busy users — no developer required.</p>
      </div>
      <ol className="max-w-3xl mx-auto space-y-4">
        {steps.map((s, i) => (
          <li key={i} className="card-soft p-6 flex gap-5 items-start">
            <div className="font-serif text-3xl italic text-bloom w-12 shrink-0 tabular-nums">{String(i + 1).padStart(2, "0")}</div>
            <div>
              <h3 className="font-semibold text-lg">{s.t}</h3>
              <p className="text-sm text-muted-foreground mt-1">{s.d}</p>
            </div>
          </li>
        ))}
      </ol>
      <div className="mt-12 text-center">
        <Link to="/contact" className="inline-flex items-center gap-2 rounded-full bg-primary text-primary-foreground px-7 py-3.5 font-medium hover:opacity-90 transition">
          Contact us <ArrowRight className="size-4" />
        </Link>
      </div>
    </section>
  );
}
