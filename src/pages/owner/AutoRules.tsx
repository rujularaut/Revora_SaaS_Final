import { useState } from "react";
import { PageHeader } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { ShieldCheck, Scale, Zap, Plus } from "lucide-react";

const modes = [
  { k: "Safe", icon: ShieldCheck, t: "Safe Mode", d: "No auto-posting. Every reply needs your approval." },
  { k: "Balanced", icon: Scale, t: "Balanced Mode", d: "Auto-reply only to simple 5★ reviews. Recommended." },
  { k: "Auto", icon: Zap, t: "Auto Mode", d: "Auto-reply to safe 4–5★. Negative reviews still need approval." },
];

const rules = [
  { id: 1, name: "Five-star empty review", cond: "Rating = 5 AND text is empty", action: "Auto-post reply", template: "No-text Rating Thanks", active: true },
  { id: 2, name: "Positive 4–5★", cond: "Rating ≥ 4 AND sentiment = positive", action: "Send for approval", template: "Five-star Thanks", active: true },
  { id: 3, name: "Low rating urgent", cond: "Rating ≤ 3", action: "Send urgent alert", template: "Sincere Apology", active: true },
  { id: 4, name: "Risky keywords", cond: "Contains: refund, rude, scam, legal, injury", action: "Skip auto-reply", template: "—", active: true },
];

export default function AutoRules() {
  const [mode, setMode] = useState("Balanced");
  return (
    <>
      <PageHeader title="Auto-Reply Rules" subtitle="Decide what gets replied automatically vs needs your YES." />
      <div className="grid md:grid-cols-3 gap-4 mb-6">
        {modes.map(m => (
          <button key={m.k} onClick={() => setMode(m.k)} className={`text-left card-soft p-6 transition ${mode === m.k ? "ring-2 ring-bloom" : "hover:shadow-glow"}`}>
            <m.icon className="size-6 text-bloom" />
            <h3 className="mt-3 font-serif text-xl">{m.t}</h3>
            <p className="text-sm text-muted-foreground mt-2">{m.d}</p>
            {m.k === "Balanced" && <StatusBadge tone="bloom" className="mt-3">Recommended</StatusBadge>}
          </button>
        ))}
      </div>

      <div className="card-soft overflow-hidden">
        <div className="flex items-center justify-between px-6 py-4 border-b border-border">
          <h3 className="font-serif text-xl">Custom rules</h3>
          <button className="rounded-full bg-primary text-primary-foreground px-4 py-2 text-sm font-medium inline-flex items-center gap-2"><Plus className="size-3.5" /> Add rule</button>
        </div>
        {rules.map(r => (
          <div key={r.id} className="grid md:grid-cols-12 gap-4 px-6 py-4 border-b border-border/50 last:border-0 items-center">
            <div className="md:col-span-3">
              <div className="font-medium text-sm">{r.name}</div>
              <div className="text-xs text-muted-foreground mt-0.5">Template · {r.template}</div>
            </div>
            <div className="md:col-span-5 text-sm text-muted-foreground font-mono">{r.cond}</div>
            <div className="md:col-span-3"><StatusBadge tone="bloom">{r.action}</StatusBadge></div>
            <div className="md:col-span-1 flex md:justify-end">
              <label className="inline-flex items-center cursor-pointer">
                <input type="checkbox" defaultChecked={r.active} className="sr-only peer" />
                <span className="relative w-9 h-5 bg-secondary rounded-full peer-checked:bg-bloom transition before:absolute before:left-0.5 before:top-0.5 before:size-4 before:bg-white before:rounded-full peer-checked:before:translate-x-4 before:transition" />
              </label>
            </div>
          </div>
        ))}
      </div>
    </>
  );
}
