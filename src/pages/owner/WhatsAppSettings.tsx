import { PageHeader } from "@/components/dashboard/StatCard";
import { MessageCircle, Send } from "lucide-react";

export default function WhatsAppSettings() {
  return (
    <>
      <PageHeader title="WhatsApp / SMS Settings" subtitle="Configure how approval messages reach you." />
      <div className="grid lg:grid-cols-2 gap-4">
        <div className="card-soft p-6 space-y-5">
          <Field label="Primary approval phone (WhatsApp)" defaultValue="+91 98xxx 12345" />
          <Field label="Backup phone (SMS)" defaultValue="+91 98xxx 99999" />
          <div>
            <label className="text-sm font-medium">Preferred channel</label>
            <div className="mt-2 flex gap-2">
              {["WhatsApp", "SMS", "Both"].map(c => (
                <button key={c} className={`rounded-full px-4 py-2 text-sm ${c === "WhatsApp" ? "bg-primary text-primary-foreground" : "border border-border"}`}>{c}</button>
              ))}
            </div>
          </div>
          <div>
            <label className="text-sm font-medium">Alert frequency</label>
            <select className="mt-1.5 w-full rounded-lg border border-input bg-background px-3 py-2 text-sm">
              <option>Instant</option><option>Hourly digest</option><option>Daily digest</option>
            </select>
          </div>
          <button className="rounded-full bg-primary text-primary-foreground px-5 py-2.5 text-sm font-medium inline-flex items-center gap-2"><Send className="size-3.5" /> Send test message</button>
        </div>
        <div className="card-soft p-6">
          <div className="text-xs font-bold uppercase tracking-wider text-bloom mb-3 flex items-center gap-1.5"><MessageCircle className="size-4" /> WhatsApp preview</div>
          <div className="rounded-2xl bg-[hsl(140,30%,95%)] dark:bg-secondary p-4 max-w-sm ml-auto text-sm space-y-1">
            <div className="font-semibold">ReviewPilot AI</div>
            <p>🌟 New 5★ review at Glow Salon — Pune from Eleanor Vance</p>
            <p className="italic">"The attention to detail was exceptional…"</p>
            <p className="pt-2 border-t border-foreground/10">Suggested reply:</p>
            <p>"Dear Eleanor, we are delighted to hear our team made your visit memorable…"</p>
            <p className="pt-2">Reply? <b>YES</b> | <b>EDIT</b> | <b>SKIP</b></p>
          </div>
        </div>
      </div>
    </>
  );
}
function Field({ label, ...rest }: any) {
  return <div><label className="text-sm font-medium">{label}</label><input {...rest} className="mt-1.5 w-full rounded-lg border border-input bg-background px-3 py-2 text-sm" /></div>;
}
