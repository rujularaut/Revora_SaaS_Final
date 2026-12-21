import { Bot, MessageSquare, Star, Languages, Bell, ShieldCheck, BarChart3, CreditCard, Tag, CheckCheck, MapPin, Settings2 } from "lucide-react";

// Only what works today. What does not is listed below the grid.
const features = [
  { i: ShieldCheck, t: "Google Business connection", d: "Connect through Google's own sign-in. We never see your password. In limited testing for now." },
  { i: Star, t: "Review inbox", d: "Search and filter your reviews, and see where each reply stands." },
  { i: Bot, t: "AI reply drafts", d: "Suggestions that follow the tone and the instructions you set. For reviews you add yourself, not for Google reviews yet." },
  { i: MessageSquare, t: "WhatsApp approvals", d: "Answer an alert with YES, EDIT or SKIP from your phone." },
  { i: Bell, t: "Negative reviews", d: "Reviews with 1 or 2 stars in one list, with a WhatsApp alert for those you add yourself." },
  { i: CheckCheck, t: "Automatic approval", d: "Optional for each location, for manually added reviews with 4 or 5 stars." },
  { i: MapPin, t: "Multiple locations", d: "Manage your outlets from one dashboard." },
  { i: Settings2, t: "Tone selection", d: "Warm, formal, premium, apologetic and more." },
  { i: Languages, t: "Languages", d: "Reply in English or in the language of the review." },
  { i: BarChart3, t: "Analytics", d: "See the replies and locations of your business at a glance." },
  { i: CreditCard, t: "Billing", d: "Pay per month or per year through Razorpay, with receipts." },
  { i: Tag, t: "Coupons", d: "Apply promotional codes at checkout." },
];

export default function Features() {
  return (
    <section className="container py-24">
      <div className="text-center max-w-2xl mx-auto mb-16">
        <span className="eyebrow">Capabilities</span>
        <h1 className="editorial-h1 mt-3">What TickReply <span className="italic">does</span> for your reviews</h1>
      </div>
      <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-5 max-w-6xl mx-auto">
        {features.map((f, i) => (
          <div key={i} className="card-soft p-6 hover:shadow-glow transition-shadow">
            <div className="size-10 rounded-lg bg-bloom-soft text-bloom grid place-items-center mb-4"><f.i className="size-5" /></div>
            <h3 className="font-semibold">{f.t}</h3>
            <p className="text-sm text-muted-foreground mt-1.5 leading-relaxed">{f.d}</p>
          </div>
        ))}
      </div>
      <p className="max-w-2xl mx-auto mt-12 text-center text-sm text-muted-foreground">
        Not available yet: publishing replies on Google from TickReply, WhatsApp alerts for reviews imported from Google, and scheduled reports.
      </p>
    </section>
  );
}
