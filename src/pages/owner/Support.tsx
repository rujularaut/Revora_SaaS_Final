import { PageHeader } from "@/components/dashboard/StatCard";
import { MessageCircle, Mail, Phone } from "lucide-react";

export default function Support() {
  return (
    <>
      <PageHeader title="Support" subtitle="We're here when you need us." />
      <div className="grid md:grid-cols-3 gap-4 mb-8">
        <Channel icon={MessageCircle} label="WhatsApp" value="+91 98xxx 00000" />
        <Channel icon={Phone} label="SMS" value="+91 98xxx 11111" />
        <Channel icon={Mail} label="Email" value="hello@reviewpilot.ai" />
      </div>
      <div className="card-soft p-6">
        <h3 className="font-serif text-xl mb-4">Open a ticket</h3>
        <form className="space-y-4">
          <Field label="Subject" />
          <div>
            <label className="text-sm font-medium">Describe your issue</label>
            <textarea rows={5} className="mt-1.5 w-full rounded-lg border border-input bg-background p-3 text-sm" />
          </div>
          <button className="rounded-full bg-primary text-primary-foreground px-5 py-2.5 text-sm font-medium">Submit ticket</button>
        </form>
      </div>
    </>
  );
}
function Channel({ icon: Icon, label, value }: any) {
  return (
    <div className="card-soft p-5 flex items-center gap-4">
      <div className="size-10 rounded-lg bg-bloom-soft text-bloom grid place-items-center"><Icon className="size-5" /></div>
      <div><div className="text-xs uppercase tracking-wider text-muted-foreground">{label}</div><div className="font-medium">{value}</div></div>
    </div>
  );
}
function Field({ label, ...rest }: any) {
  return <div><label className="text-sm font-medium">{label}</label><input {...rest} className="mt-1.5 w-full rounded-lg border border-input bg-background px-3 py-2 text-sm" /></div>;
}
