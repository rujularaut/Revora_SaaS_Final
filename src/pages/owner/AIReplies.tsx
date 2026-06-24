import { useState } from "react";
import { PageHeader } from "@/components/dashboard/StatCard";
import { Bot, Sparkles } from "lucide-react";

const tones = ["Warm", "Casual", "Formal", "Professional", "Friendly", "Apologetic", "Premium"];
const langs = ["English", "Hindi", "Hinglish", "Auto-detect"];

export default function AIReplies() {
  const [tone, setTone] = useState("Warm");
  const [lang, setLang] = useState("Auto-detect");
  return (
    <>
      <PageHeader title="AI Replies" subtitle="Define the voice your AI uses on every reply." />
      <div className="grid lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 space-y-4">
          <div className="card-soft p-6">
            <h3 className="font-serif text-xl mb-4">Default tone</h3>
            <div className="flex flex-wrap gap-2">
              {tones.map(t => (
                <button key={t} onClick={() => setTone(t)} className={`rounded-full px-4 py-2 text-sm font-medium transition ${tone === t ? "bg-primary text-primary-foreground" : "border border-border hover:bg-secondary"}`}>{t}</button>
              ))}
            </div>
          </div>
          <div className="card-soft p-6">
            <h3 className="font-serif text-xl mb-2">Custom business instruction</h3>
            <p className="text-sm text-muted-foreground mb-3">Guide the AI with one or two sentences about your brand voice.</p>
            <textarea rows={4} defaultValue="Always thank customers warmly, keep replies short, and mention our business name." className="w-full rounded-lg border border-input bg-background p-3 text-sm focus:outline-none focus:ring-2 focus:ring-ring" />
          </div>
          <div className="card-soft p-6">
            <h3 className="font-serif text-xl mb-4">Language preference</h3>
            <div className="flex flex-wrap gap-2">
              {langs.map(l => (
                <button key={l} onClick={() => setLang(l)} className={`rounded-full px-4 py-2 text-sm font-medium transition ${lang === l ? "bg-primary text-primary-foreground" : "border border-border hover:bg-secondary"}`}>{l}</button>
              ))}
            </div>
          </div>
          <div className="flex justify-end">
            <button className="rounded-full bg-primary text-primary-foreground px-6 py-2.5 text-sm font-medium">Save settings</button>
          </div>
        </div>
        <div className="card-soft p-6 h-fit lg:sticky lg:top-20">
          <div className="flex items-center gap-2 mb-3">
            <Sparkles className="size-4 text-bloom" />
            <span className="text-xs font-bold uppercase tracking-wider text-bloom">AI Preview</span>
          </div>
          <div className="rounded-lg bg-secondary/50 p-4 text-sm">
            <div className="text-xs text-muted-foreground mb-1">Sample review · 5★</div>
            <p className="italic">"Best haircut I've had in years! The team was so welcoming."</p>
          </div>
          <div className="mt-4 rounded-lg border border-bloom/20 bg-bloom/5 p-4 text-sm">
            <div className="text-xs font-bold uppercase tracking-wider text-bloom mb-1 flex items-center gap-1.5"><Bot className="size-3" /> Generated reply · {tone}</div>
            <p>Thank you so much! It means the world to hear that. Our team at Glow Salon can't wait to welcome you back soon.</p>
          </div>
        </div>
      </div>
    </>
  );
}
