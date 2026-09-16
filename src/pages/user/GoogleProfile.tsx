import { PageHeader } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { ShieldCheck, RefreshCw, Plug, X } from "lucide-react";

export default function GoogleProfile() {
  return (
    <>
      <PageHeader title="Google Business Profile" subtitle="Manage your secure connection to Google." />
      <div className="card-soft p-8">
        <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
          <div className="flex items-start gap-4">
            <div className="size-12 rounded-xl bg-bloom-soft text-bloom grid place-items-center"><ShieldCheck className="size-6" /></div>
            <div>
              <div className="flex items-center gap-2">
                <h3 className="font-serif text-2xl">Connected</h3>
                <StatusBadge tone="connected">Healthy</StatusBadge>
              </div>
              <p className="text-sm text-muted-foreground mt-1">Authorized via Google OAuth · aarav@glowsalon.in</p>
            </div>
          </div>
          <div className="flex gap-2">
            <button className="rounded-full border border-border px-4 py-2 text-sm font-medium inline-flex items-center gap-2"><RefreshCw className="size-3.5" /> Sync reviews</button>
            <button className="rounded-full border border-border px-4 py-2 text-sm font-medium inline-flex items-center gap-2"><Plug className="size-3.5" /> Reconnect</button>
            <button className="rounded-full border border-destructive/30 text-destructive px-4 py-2 text-sm font-medium inline-flex items-center gap-2"><X className="size-3.5" /> Disconnect</button>
          </div>
        </div>
        <div className="grid sm:grid-cols-4 gap-4 mt-8 pt-8 border-t border-border">
          <Detail label="Profiles connected" value="2" />
          <Detail label="Locations" value="4" />
          <Detail label="Last sync" value="2 min ago" />
          <Detail label="Token status" value="Valid" tone="connected" />
        </div>
        <div className="mt-8 rounded-lg bg-secondary/50 p-4 text-sm text-muted-foreground">
          <ShieldCheck className="inline size-4 mr-2 text-bloom" />
          We never store your Google password. You connect securely using OAuth and can revoke access at any time.
        </div>
      </div>
    </>
  );
}

function Detail({ label, value, tone }: { label: string; value: string; tone?: any }) {
  return (
    <div>
      <div className="text-xs uppercase tracking-wider text-muted-foreground">{label}</div>
      {tone ? <StatusBadge tone={tone} className="mt-2">{value}</StatusBadge> : <div className="mt-1 font-medium">{value}</div>}
    </div>
  );
}
