import { Link } from "react-router-dom";
import { ArrowRight, Sparkles, MessageSquare, ShieldCheck, Star, CheckCircle2 } from "lucide-react";

const steps = [
  { n: "01", t: "Connect", d: "Link your Google Business Profile in seconds via secure OAuth." },
  { n: "02", t: "Locations", d: "Pick one or many locations. Multi-brand, multi-city, no limits." },
  { n: "03", t: "Tone & Templates", d: "Choose a brand voice — warm, formal, premium — and craft templates." },
  { n: "04", t: "WhatsApp Alerts", d: "New review? You get a message with the AI draft, ready to approve." },
  { n: "05", t: "YES / EDIT / SKIP", d: "One tap to approve, refine, or skip. From your phone." },
  { n: "06", t: "Auto-Posted", d: "Approved replies post directly to Google. You stay in control." },
];

export default function Home() {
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
            ReviewPilot AI helps restaurants, salons, clinics, gyms, and local businesses generate smart review replies, get WhatsApp approval, and post responses automatically.
          </p>
          <div className="mt-10 flex flex-col sm:flex-row items-center justify-center gap-3">
            <Link to="/signup" className="inline-flex items-center gap-2 rounded-full bg-primary text-primary-foreground px-7 py-3.5 font-medium hover:opacity-90 transition shadow-soft">
              Get Started <ArrowRight className="size-4" />
            </Link>
            <Link to="/contact" className="rounded-full border border-border bg-card px-7 py-3.5 font-medium hover:bg-secondary transition">Book Demo</Link>
          </div>
          <div className="mt-10 flex items-center justify-center gap-6 text-xs text-muted-foreground">
            <span className="flex items-center gap-1.5"><ShieldCheck className="size-4" /> OAuth secured</span>
            <span className="flex items-center gap-1.5"><Sparkles className="size-4" /> Gemini-powered</span>
            <span className="flex items-center gap-1.5"><MessageSquare className="size-4" /> WhatsApp approvals</span>
          </div>
        </div>

        {/* Dashboard preview */}
        <div className="container pb-24">
          <div className="relative max-w-6xl mx-auto">
            <div className="absolute -inset-4 bg-bloom/10 blur-3xl rounded-[3rem] -z-10" />
            <div className="card-soft overflow-hidden">
              <div className="border-b border-border/60 px-6 py-4 flex items-center justify-between bg-secondary/40">
                <div className="flex items-center gap-3 text-sm">
                  <span className="font-semibold tracking-tight">Reputation Hub</span>
                  <span className="h-3 w-px bg-border" />
                  <span className="text-muted-foreground">All Locations · 4 connected</span>
                </div>
                <span className="text-xs text-muted-foreground">Last sync · 2 min ago</span>
              </div>
              <div className="grid md:grid-cols-12">
                <div className="md:col-span-3 border-r border-border/60 p-6 space-y-3 bg-background/50">
                  <div className="text-[11px] uppercase tracking-widest text-muted-foreground font-semibold">Avg Rating</div>
                  <div className="font-serif text-5xl tabular-nums">4.82</div>
                  <div className="text-xs text-teal font-medium">+0.14 this month</div>
                  <div className="pt-6 space-y-2 text-sm">
                    <div className="flex justify-between"><span className="text-muted-foreground">Reviews</span><span className="tabular-nums">1,180</span></div>
                    <div className="flex justify-between"><span className="text-muted-foreground">Replies posted</span><span className="tabular-nums">1,062</span></div>
                    <div className="flex justify-between"><span className="text-muted-foreground">Pending</span><span className="tabular-nums">18</span></div>
                  </div>
                </div>
                <div className="md:col-span-9 p-6 md:p-8 space-y-4">
                  <ReviewMock name="Eleanor Vance" stars={5} sentiment="Positive" text="The attention to detail during my visit was exceptional. The staff anticipated my needs before I even voiced them." draft="Dear Eleanor, we are delighted to hear our team made your visit memorable. Anticipating our guests' needs is at the heart of our service philosophy…" highlight />
                  <ReviewMock name="Julian Thorne" stars={4} sentiment="Neutral" text="The atmosphere was refined, though wait time was longer than anticipated." draft="" />
                </div>
              </div>
            </div>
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
          <h2 className="editorial-h2 mt-4">Plans start from <span className="italic">₹499</span> / month</h2>
          <p className="mt-4 text-muted-foreground">Full pricing, offers and team plans available after login.</p>
          <Link to="/signup" className="mt-8 inline-flex items-center gap-2 rounded-full bg-primary text-primary-foreground px-7 py-3.5 font-medium">
            Sign up to view pricing <ArrowRight className="size-4" />
          </Link>
        </div>
      </section>

      {/* Testimonial strip */}
      <section className="container py-20">
        <div className="grid md:grid-cols-3 gap-6">
          {[
            { q: "We went from 4.1 to 4.7 stars in 3 months. Our staff finally has time back.", a: "Aarav, Glow Salon" },
            { q: "The WhatsApp approval flow is genius. I reply to reviews from my phone in seconds.", a: "Sara, Bloom Café" },
            { q: "Negative review alerts saved our reputation more than once. Worth it.", a: "Helen, Park Hotels" },
          ].map((t, i) => (
            <blockquote key={i} className="card-soft p-7">
              <p className="font-serif text-xl italic leading-relaxed">"{t.q}"</p>
              <footer className="mt-5 text-sm text-muted-foreground">— {t.a}</footer>
            </blockquote>
          ))}
        </div>
      </section>
    </>
  );
}

function ReviewMock({ name, stars, sentiment, text, draft, highlight = false }: { name: string; stars: number; sentiment: string; text: string; draft: string; highlight?: boolean }) {
  return (
    <div className={`rounded-xl border p-5 ${highlight ? "border-bloom/30 bg-bloom/5" : "border-border/60 bg-background"}`}>
      <div className="flex items-start justify-between">
        <div className="flex items-center gap-3">
          <div className="size-10 rounded-full bg-secondary grid place-items-center text-sm font-semibold">{name.split(" ").map(n => n[0]).join("")}</div>
          <div>
            <div className="font-medium text-sm">{name}</div>
            <div className="text-xs text-muted-foreground">
              {Array.from({ length: stars }).map((_, i) => "★").join("")}{Array.from({ length: 5 - stars }).map((_, i) => "☆").join("")} · 2h ago
            </div>
          </div>
        </div>
        <span className={`text-[10px] font-bold uppercase tracking-wider px-2 py-1 rounded ${sentiment === "Positive" ? "bg-teal/10 text-teal" : "bg-secondary text-muted-foreground"}`}>{sentiment}</span>
      </div>
      <p className="mt-3 text-sm text-foreground/80">{text}</p>
      {draft && (
        <div className="mt-4 bg-card border border-border/60 rounded-lg p-4">
          <div className="text-[10px] font-bold tracking-widest text-bloom uppercase mb-2">Suggested Reply</div>
          <p className="text-sm text-foreground/70 mb-4">{draft}</p>
          <div className="flex flex-wrap gap-2">
            <button className="rounded-md bg-primary text-primary-foreground px-3 py-1.5 text-xs font-medium inline-flex items-center gap-1"><CheckCircle2 className="size-3" /> Approve & Post</button>
            <button className="rounded-md border border-border px-3 py-1.5 text-xs">Edit</button>
            <button className="rounded-md border border-border px-3 py-1.5 text-xs">Skip</button>
          </div>
        </div>
      )}
    </div>
  );
}
