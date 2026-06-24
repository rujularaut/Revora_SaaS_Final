const steps = [
  { t: "Sign up", d: "Create your owner account in 30 seconds." },
  { t: "Choose a plan", d: "Starter, Growth or Pro. Cancel anytime." },
  { t: "Pay securely", d: "Razorpay for India, Stripe for international customers." },
  { t: "Connect Google Business Profile", d: "OAuth handshake — we never store passwords." },
  { t: "Pick locations", d: "Single shop or 50 outlets. Multi-location built in." },
  { t: "Tone & templates", d: "Pick a voice and seed reusable response templates." },
  { t: "Auto-reply rules", d: "Decide what gets replied automatically vs needs approval." },
  { t: "WhatsApp / SMS", d: "Add the phone number that should approve replies." },
  { t: "Approve & relax", d: "We message you on every review. YES, EDIT, SKIP — done." },
];

export default function HowItWorks() {
  return (
    <section className="container py-24">
      <div className="text-center max-w-2xl mx-auto mb-16">
        <span className="eyebrow">How it works</span>
        <h1 className="editorial-h1 mt-3">From signup to <span className="italic">reply</span> in minutes</h1>
        <p className="mt-5 text-muted-foreground">A linear, calm flow designed for busy owners — no developer required.</p>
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
    </section>
  );
}
