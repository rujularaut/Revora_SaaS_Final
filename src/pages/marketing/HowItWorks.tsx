const steps = [
  { t: "Sign up", d: "Create your account and confirm your phone number with a WhatsApp code." },
  { t: "Try it", d: "Your trial runs for 14 days. You need no card for it." },
  { t: "Connect Google Business Profile", d: "Through Google's own sign-in, so we never see your password. In limited testing for now." },
  { t: "Pick locations", d: "One shop or several outlets." },
  { t: "Tone", d: "Pick a voice of your choice and add your own instructions." },
  { t: "WhatsApp", d: "Add the phone number that should get alerts about negative reviews you add." },
  { t: "Decide", d: "Approve a draft, change it or skip it: in the dashboard, or with YES, EDIT or SKIP on WhatsApp." },
  { t: "Post on Google", d: "Post the approved reply on Google yourself. TickReply cannot publish for you yet." },
  { t: "Choose a plan", d: "Pay per month or per year through Razorpay. Plans do not renew automatically." },
];

export default function HowItWorks() {
  return (
    <section className="container py-24">
      <div className="text-center max-w-2xl mx-auto mb-16">
        <span className="eyebrow">How it works</span>
        <h1 className="editorial-h1 mt-3">From signup to <span className="italic">reply</span></h1>
        <p className="mt-5 text-muted-foreground">Step by step, without a developer.</p>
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
