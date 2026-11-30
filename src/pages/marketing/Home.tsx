import { Link } from "react-router-dom";
import { ArrowRight, Sparkles, MessageSquare, ShieldCheck, Star } from "lucide-react";
import usePageMeta from "@/hooks/usePageMeta";

const steps = [
  { n: "01", t: "Connect", d: "Link your Google Business Profile via secure OAuth — planned; available after Google API approval." },
  { n: "02", t: "Locations", d: "Pick one or many locations. Multi-brand, multi-city, no limits." },
  { n: "03", t: "Tone", d: "Choose a brand voice — warm, formal, premium." },
  { n: "04", t: "WhatsApp Alerts", d: "New review? You get a message with the AI draft, ready to approve." },
  { n: "05", t: "YES / EDIT / SKIP", d: "One tap to approve, refine, or skip. From your phone." },
  { n: "06", t: "Auto-Posted", d: "Approved replies post to Google — planned; available after Google API approval." },
];

export default function Home() {
  usePageMeta(
    "Home | TickReply",
    "TickReply helps restaurants, salons, clinics, gyms, and local businesses generate smart review replies, get WhatsApp approval, and post responses automatically.",
  );

  return (
    <>
      {/* Hero */}
      <section className="relative overflow-hidden">
        <div className="absolute inset-0 -z-10 surface-linen" />
        <div className="absolute -top-32 left-1/2 -translate-x-1/2 size-[640px] rounded-full bg-bloom/10 blur-3xl -z-10" />
        <div className="container py-24 md:py-32 text-center">
          <span className="eyebrow border border-border/70 rounded-full px-4 py-1.5 bg-card">AI-powered review management</span>
          <h1 className="editorial-h1 mt-8 max-w-4xl mx-auto text-balance">
            Reply to Google Reviews <span className="italic">Faster</span> with refined AI
          </h1>
          <p className="mt-7 max-w-2xl mx-auto text-lg leading-relaxed text-muted-foreground">
            TickReply helps restaurants, salons, clinics, gyms, and local businesses generate smart review replies, get WhatsApp approval, and post responses automatically.
          </p>
          <div className="mt-10 flex flex-col sm:flex-row items-center justify-center gap-3">
            <Link to="/contact" className="inline-flex items-center gap-2 rounded-full bg-primary text-primary-foreground px-7 py-3.5 font-medium hover:opacity-90 transition shadow-soft">
              Contact us <ArrowRight className="size-4" />
            </Link>
          </div>
          <div className="mt-10 flex items-center justify-center gap-6 text-xs text-muted-foreground">
            <span className="flex items-center gap-1.5"><ShieldCheck className="size-4" /> OAuth secured</span>
            <span className="flex items-center gap-1.5"><Sparkles className="size-4" /> Gemini-powered</span>
            <span className="flex items-center gap-1.5"><MessageSquare className="size-4" /> WhatsApp approvals</span>
          </div>
        </div>
      </section>

      {/* Workflow */}
      <section className="container py-20">
        <div className="text-center max-w-2xl mx-auto mb-16">
          <span className="eyebrow">The Process</span>
          <h2 className="editorial-h2 mt-3">Six steps to a perfect <span className="italic">reputation</span></h2>
        </div>
        <div className="grid md:grid-cols-3 gap-6">
          {steps.map(s => (
            <div key={s.n} className="card-soft p-7">
              <div className="font-serif text-4xl text-bloom italic">{s.n}</div>
              <h3 className="mt-4 text-lg font-semibold">{s.t}</h3>
              <p className="mt-2 text-sm text-muted-foreground leading-relaxed">{s.d}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Pricing teaser */}
      <section className="container py-20">
        <div className="card-soft p-10 md:p-14 text-center max-w-3xl mx-auto bg-gradient-to-br from-card to-secondary/40">
          <Star className="size-6 text-bloom mx-auto" />
          <h2 className="editorial-h2 mt-4">Interested in TickReply?</h2>
          <p className="mt-4 text-muted-foreground">TickReply is currently in development. Get in touch to learn more or register your interest.</p>
          <Link to="/contact" className="mt-8 inline-flex items-center gap-2 rounded-full bg-primary text-primary-foreground px-7 py-3.5 font-medium">
            Contact us <ArrowRight className="size-4" />
          </Link>
        </div>
      </section>
    </>
  );
}
