export default function About() {
  return (
    <section className="container py-24 max-w-3xl">
      <span className="eyebrow">Our mission</span>
      <h1 className="editorial-h1 mt-3">We help small businesses <span className="italic">protect</span> their online reputation</h1>
      <div className="prose prose-slate mt-10 space-y-6 text-lg text-foreground/80 leading-relaxed font-serif">
        <p>
          Every review is a customer reaching out. Most owners we met were overwhelmed — replying to reviews felt like another chore on a never-ending list, and silence was costing them stars.
        </p>
        <p>
          ReviewPilot AI was built to give owners back their time without giving up their voice. Our AI drafts thoughtful, brand-aligned responses; you approve them in a tap on WhatsApp.
        </p>
        <p>
          We believe technology should feel like a calm, capable assistant — not another notification. That's the standard we hold ourselves to.
        </p>
      </div>
      <div className="mt-16 grid sm:grid-cols-3 gap-6">
        {[
          { k: "1.2M+", v: "Replies generated" },
          { k: "8,400+", v: "Locations connected" },
          { k: "4.7★", v: "Average customer rating lift" },
        ].map((s, i) => (
          <div key={i} className="card-soft p-6 text-center">
            <div className="font-serif text-4xl">{s.k}</div>
            <div className="text-sm text-muted-foreground mt-1">{s.v}</div>
          </div>
        ))}
      </div>
    </section>
  );
}
