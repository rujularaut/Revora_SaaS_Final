import { Bot, MessageSquare, Bell, Layers, FileText, ShieldCheck, BarChart3, CreditCard, Tag, Building2, Wand2, MapPin, Settings2, Languages, Star } from "lucide-react";
import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import usePageMeta from "@/hooks/usePageMeta";

const features = [
  { i: ShieldCheck, t: "Google Business OAuth", d: "Secure, password-less integration with Google — planned; available after Google API approval.", planned: true },
  { i: Star, t: "Read & post Google reviews", d: "Two-way sync — reviews in, replies out — planned; available after Google API approval.", planned: true },
  { i: Bot, t: "Gemini AI replies", d: "Context-aware drafts trained on your brand voice." },
  { i: MessageSquare, t: "WhatsApp approvals", d: "YES · EDIT · SKIP from your phone." },
  { i: Bell, t: "Negative review alerts", d: "Urgent push the moment a 1-2 star lands." },
  { i: Wand2, t: "Auto-reply rules", d: "Safe, Balanced or Auto modes — your call." },
  { i: MapPin, t: "Multi-location support", d: "Manage 1 or 100 outlets from one dashboard." },
  { i: FileText, t: "Response templates", d: "Reusable replies for every scenario." },
  { i: Settings2, t: "Tone selection", d: "Warm, formal, premium, apologetic and more." },
  { i: Languages, t: "Multi-language", d: "English, auto-detect." },
  { i: BarChart3, t: "Analytics & reports", d: "Weekly and monthly performance digest." },
  { i: CreditCard, t: "Subscription billing", d: "Razorpay with invoices." },
  { i: Tag, t: "Offers & coupons", d: "Apply promotional codes at checkout." },
  { i: Building2, t: "Admin dashboards", d: "Founder view of users, revenue and AI cost." },
  { i: Layers, t: "Templates marketplace", d: "System + custom + AI-enhanced templates." },
];

export default function Features() {
  usePageMeta(
    "Features | TickReply",
    "Explore Gemini AI replies, WhatsApp approvals, multi-location support, response templates, and analytics.",
  );

  return (
    <section className="container py-24">
      <div className="text-center max-w-2xl mx-auto mb-16">
        <span className="eyebrow">Capabilities</span>
        <h1 className="editorial-h1 mt-3">Everything you need to <span className="italic">cultivate</span> reputation</h1>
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
      <div className="mt-16 text-center">
        <Link to="/contact" className="inline-flex items-center gap-2 rounded-full bg-primary text-primary-foreground px-7 py-3.5 font-medium hover:opacity-90 transition">
          Contact us <ArrowRight className="size-4" />
        </Link>
      </div>
    </section>
  );
}
