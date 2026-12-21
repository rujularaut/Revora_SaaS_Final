import { Link } from "react-router-dom";
import { ArrowRight, Sparkles, MessageSquare, ShieldCheck, Star, CheckCircle2 } from "lucide-react";

const steps = [
  { n: "01", t: "Connect", d: "Link your Google Business Profile through Google's own sign-in. We never see your password." },
  { n: "02", t: "Locations", d: "Add your locations and see their reviews in one inbox." },
  { n: "03", t: "Tone", d: "Choose a voice for your replies: warm, formal, premium and more." },
  { n: "04", t: "Draft", d: "Write your own reply. For reviews you add yourself, AI can suggest one." },
  { n: "05", t: "YES / EDIT / SKIP", d: "Approve, change or skip each reply in the dashboard, or answer a WhatsApp alert." },
  { n: "06", t: "Post", d: "Post the approved reply on Google yourself. Publishing from TickReply is not available yet." },
];

export default function Home() {
  return (
    <>
      {/* Hero */}
      <section className="relative overflow-hidden">
        <div className="absolute inset-0 -z-10 surface-linen" />
        <div className="absolute -top-32 left-1/2 -translate-x-1/2 size-[640px] rounded-full bg-bloom/10 blur-3xl -z-10" />
        <div className="container py-24 md:py-32 text-center">
          <span className="eyebrow border border-border/70 rounded-full px-4 py-1.5 bg-card">Review management with AI drafts</span>
          <h1 className="editorial-h1 mt-8 max-w-4xl mx-auto text-balance">
            Answer your reviews <span className="italic">with care</span>, and a little help from AI
          </h1>
          <p className="mt-7 max-w-2xl mx-auto text-lg leading-relaxed text-muted-foreground">
            TickReply AI helps restaurants, salons, clinics, gyms, and local businesses draft replies to their reviews. You decide which replies to use.
          </p>
          <div className="mt-10 flex flex-col sm:flex-row items-center justify-center gap-3">
            <Link to="/signup" className="inline-flex items-center gap-2 rounded-full bg-primary text-primary-foreground px-7 py-3.5 font-medium hover:opacity-90 transition shadow-soft">
              Start 14-day trial <ArrowRight className="size-4" />
            </Link>
            <Link to="/how-it-works" className="rounded-full border border-border bg-card px-7 py-3.5 font-medium hover:bg-secondary transition">How it works</Link>
          </div>
          <div className="mt-10 flex flex-wrap items-center justify-center gap-x-6 gap-y-3 text-xs text-muted-foreground">
            <span className="flex items-center gap-1.5"><ShieldCheck className="size-4" /> Google sign-in (OAuth)</span>
            <span className="flex items-center gap-1.5"><Sparkles className="size-4" /> Drafts by Google Gemini</span>
            <span className="flex items-center gap-1.5"><MessageSquare className="size-4" /> WhatsApp approvals</span>
          </div>
          <p className="mt-6 max-w-xl mx-auto text-xs text-muted-foreground">
            The Google connection is in limited testing: only approved test accounts can connect for now. AI drafts are not available for Google reviews yet.
          </p>
        </div>

        {/* Example */}
        <div className="container pb-24">
          <figure className="relative max-w-3xl mx-auto">
            <div className="absolute -inset-4 bg-bloom/10 blur-3xl rounded-[3rem] -z-10" />
            <div className="card-soft p-6 md:p-8 space-y-4">
              <ReviewExample name="Customer A" stars={5} text="The attention to detail during my visit was exceptional. The staff anticipated my needs before I even voiced them." draft="Thank you for your kind words! We are delighted to hear that our team made your visit memorable." />
              <ReviewExample name="Customer B" stars={4} text="The atmosphere was refined, though wait time was longer than anticipated." />
            </div>
            <figcaption className="mt-4 text-center text-xs text-muted-foreground">Illustration with made-up reviews, not real customers.</figcaption>
          </figure>
        </div>
      </section>

      {/* Workflow */}
      <section className="container py-20">
        <div className="text-center max-w-2xl mx-auto mb-16">
          <span className="eyebrow">The Process</span>
          <h2 className="editorial-h2 mt-3">Six steps from review to <span className="italic">reply</span></h2>
        </div>
        <div className="grid md:grid-cols-3 gap-6">
          {steps.map((s) => (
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
          <h2 className="editorial-h2 mt-4">Try it for <span className="italic">14 days</span></h2>
          <p className="mt-4 text-muted-foreground">Plans and prices are shown in your account. You pay nothing until you choose one.</p>
          <Link to="/signup" className="mt-8 inline-flex items-center gap-2 rounded-full bg-primary text-primary-foreground px-7 py-3.5 font-medium">
            Create an account <ArrowRight className="size-4" />
          </Link>
        </div>
      </section>
    </>
  );
}

function ReviewExample({ name, stars, text, draft }: { name: string; stars: number; text: string; draft?: string }) {
  return (
    <div className={`rounded-xl border p-5 ${draft ? "border-bloom/30 bg-bloom/5" : "border-border/60 bg-background"}`}>
      <div className="flex items-center gap-3">
        <div className="size-10 rounded-full bg-secondary grid place-items-center text-sm font-semibold">{name.slice(-1)}</div>
        <div>
          <div className="font-medium text-sm">{name}</div>
          <div className="text-xs text-muted-foreground" aria-label={`${stars} of 5 stars`}>{"★".repeat(stars)}{"☆".repeat(5 - stars)}</div>
        </div>
      </div>
      <p className="mt-3 text-sm text-foreground/80">{text}</p>
      {draft && (
        <div className="mt-4 bg-card border border-border/60 rounded-lg p-4">
          <div className="text-[10px] font-bold tracking-widest text-bloom uppercase mb-2">Suggested Reply</div>
          <p className="text-sm text-foreground/70 mb-4">{draft}</p>
          {/* A picture of the buttons: they do nothing here. */}
          <div className="flex flex-wrap gap-2 select-none" aria-hidden="true">
            <span className="rounded-md bg-primary text-primary-foreground px-3 py-1.5 text-xs font-medium inline-flex items-center gap-1"><CheckCircle2 className="size-3" /> Approve reply</span>
            <span className="rounded-md border border-border px-3 py-1.5 text-xs">Edit</span>
            <span className="rounded-md border border-border px-3 py-1.5 text-xs">Skip</span>
          </div>
        </div>
      )}
    </div>
  );
}
