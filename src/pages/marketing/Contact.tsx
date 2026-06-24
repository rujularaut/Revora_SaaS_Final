import { Mail, MessageCircle, Phone, Calendar } from "lucide-react";

export default function Contact() {
  return (
    <section className="container py-24">
      <div className="grid lg:grid-cols-2 gap-12 max-w-6xl mx-auto">
        <div>
          <span className="eyebrow">Talk to us</span>
          <h1 className="editorial-h1 mt-3">We'd love to <span className="italic">hear</span> from you</h1>
          <p className="mt-5 text-muted-foreground leading-relaxed max-w-md">
            Questions, demos, custom plans — pick the channel that suits you best. Real humans reply within a few hours.
          </p>
          <div className="mt-10 space-y-4">
            <ContactRow icon={MessageCircle} label="WhatsApp support" value="+91 98xxx 00000" />
            <ContactRow icon={Phone} label="SMS support" value="+91 98xxx 11111" />
            <ContactRow icon={Mail} label="Email" value="hello@reviewpilot.ai" />
            <ContactRow icon={Calendar} label="Book a demo" value="30-min walkthrough" />
          </div>
        </div>
        <form onSubmit={e => e.preventDefault()} className="card-soft p-8 space-y-5">
          <Field label="Name" placeholder="Your full name" />
          <Field label="Email" type="email" placeholder="you@business.com" />
          <Field label="Business name" placeholder="Glow Salon" />
          <div>
            <label className="text-sm font-medium">Message</label>
            <textarea rows={5} className="mt-1.5 w-full rounded-lg border border-input bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-ring" placeholder="Tell us about your business…" />
          </div>
          <button className="w-full rounded-full bg-primary text-primary-foreground py-3 font-medium hover:opacity-90">Send message</button>
        </form>
      </div>
    </section>
  );
}

function ContactRow({ icon: Icon, label, value }: any) {
  return (
    <div className="flex items-center gap-4 card-soft p-4">
      <div className="size-10 rounded-lg bg-bloom-soft text-bloom grid place-items-center"><Icon className="size-5" /></div>
      <div>
        <div className="text-xs uppercase tracking-wider text-muted-foreground">{label}</div>
        <div className="font-medium">{value}</div>
      </div>
    </div>
  );
}
function Field({ label, ...rest }: any) {
  return (
    <div>
      <label className="text-sm font-medium">{label}</label>
      <input {...rest} className="mt-1.5 w-full rounded-lg border border-input bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-ring" />
    </div>
  );
}
