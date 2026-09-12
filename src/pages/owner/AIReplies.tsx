import { useState, useEffect } from "react";
import { PageHeader } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { Bot, Sparkles, ShieldCheck, Zap, Loader2 } from "lucide-react";
import { apiClient } from "@/lib/api";
import { toast } from "sonner";

const tones = ["Warm", "Casual", "Formal", "Professional", "Friendly", "Apologetic", "Premium"];
const langs = ["English", "Auto-detect"];
const modes = [
  {
    k: "Safe",
    icon: ShieldCheck,
    t: "Safe Mode",
    d: "Every reply requires approval before posting.",
  },
  {
    k: "Auto",
    icon: Zap,
    t: "Auto Mode",
    d: "Automatically replies to positive reviews while holding negative reviews for approval.",
  },
];

const previewReplies = {
  Warm:
    "Thank you so much for your wonderful review! We're thrilled you enjoyed your visit. We can't wait to welcome you back again soon.",
  Casual:
    "Thanks a ton! 😊 We're so happy you had a great experience. Hope to see you again really soon!",
  Formal:
    "Thank you for taking the time to share your valuable feedback. We sincerely appreciate your kind words and look forward to serving you again.",
  Professional:
    "Thank you for your positive review. We appreciate your trust in our team and look forward to providing you with another excellent experience.",
  Friendly:
    "Thank you! It was a pleasure serving you. Your support means a lot to our entire team. See you again soon!",
  Apologetic:
    "Thank you for sharing your feedback. We sincerely apologize that your experience did not meet expectations. Your comments have been shared with our team, and we hope to have the opportunity to serve you better in the future.",
  Premium:
    "Thank you for choosing us. Delivering exceptional experiences is our highest priority, and we're delighted to know we exceeded your expectations. We look forward to welcoming you back soon.",
};

export default function AIReplies() {
  const [tone, setTone] = useState("Warm");
  const [lang, setLang] = useState("Auto-detect");
  const [mode, setMode] = useState("Safe");
  const [instructions, setInstructions] = useState(
    "Always thank customers warmly, keep replies short, and mention our business name."
  );
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    const fetchSettings = async () => {
      try {
        setLoading(true);
        const data = await apiClient<any>("/settings/ai");
        if (data) {
          if (data.default_tone) setTone(data.default_tone);
          if (data.language_preference) setLang(data.language_preference);
          if (data.automation_mode) setMode(data.automation_mode);
          if (data.custom_instructions) setInstructions(data.custom_instructions);
        }
      } catch (err: any) {
        toast.error(err.message || "Failed to load AI settings");
      } finally {
        setLoading(false);
      }
    };
    fetchSettings();
  }, []);

  const handleSave = async () => {
    setSaving(true);
    try {
      await apiClient("/settings/ai", {
        method: "PUT",
        data: {
          default_tone: tone,
          custom_instructions: instructions,
          language_preference: lang,
          automation_mode: mode,
        },
      });
      toast.success("AI voice and automation settings saved to database!");
    } catch (err: any) {
      toast.error(err.message || "Failed to save AI settings");
    } finally {
      setSaving(false);
    }
  };

  return (
    <>
      <PageHeader title="AI Replies" subtitle="Define the voice your AI uses on every reply." />
      <div className="grid lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 space-y-4">
          <div className="card-soft p-6">
            <h3 className="font-serif text-xl mb-4">Default tone</h3>
            <div className="flex flex-wrap gap-2">
              {tones.map((t) => (
                <button
                  key={t}
                  onClick={() => setTone(t)}
                  className={`rounded-full px-4 py-2 text-sm font-medium transition ${
                    tone === t
                      ? "bg-primary text-primary-foreground shadow-sm"
                      : "border border-border hover:bg-secondary"
                  }`}
                >
                  {t}
                </button>
              ))}
            </div>
          </div>

          <div className="card-soft p-6">
            <h3 className="font-serif text-xl mb-2">Custom business instruction</h3>
            <p className="text-sm text-muted-foreground mb-3">
              Guide the AI with one or two sentences about your brand voice.
            </p>
            <textarea
              rows={4}
              value={instructions}
              onChange={(e) => setInstructions(e.target.value)}
              className="w-full rounded-lg border border-input bg-background p-3 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
            />
          </div>

          <div className="card-soft p-6">
            <h3 className="font-serif text-xl mb-4">Language preference</h3>
            <div className="flex flex-wrap gap-2">
              {langs.map((l) => (
                <button
                  key={l}
                  onClick={() => setLang(l)}
                  className={`rounded-full px-4 py-2 text-sm font-medium transition ${
                    lang === l
                      ? "bg-primary text-primary-foreground shadow-sm"
                      : "border border-border hover:bg-secondary"
                  }`}
                >
                  {l}
                </button>
              ))}
            </div>
          </div>

          <div className="card-soft p-6">
            <h3 className="font-serif text-xl mb-2">Automation</h3>
            <p className="text-sm text-muted-foreground mb-6">Choose how AI replies are handled.</p>

            {/* Mode Selection */}
            <div className="grid md:grid-cols-2 gap-6">
              {modes.map((m) => (
                <button
                  key={m.k}
                  onClick={() => setMode(m.k)}
                  className={`group relative text-left card-soft p-8 transition-all duration-300 ${
                    mode === m.k ? "ring-2 ring-bloom shadow-glow" : "hover:shadow-glow hover:-translate-y-1"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <m.icon className="size-8 text-bloom" />
                    {mode === m.k && <StatusBadge tone="bloom">Selected</StatusBadge>}
                  </div>
                  <h3 className="mt-5 font-serif text-2xl">{m.t}</h3>
                  <p className="mt-3 text-sm text-muted-foreground leading-relaxed">{m.d}</p>
                </button>
              ))}
            </div>

            {/* Current Mode Summary */}
            <div className="card-soft mt-8 p-6">
              <div className="flex items-center justify-between flex-wrap gap-4">
                <div>
                  <p className="text-sm text-muted-foreground">Current Auto-Reply Mode</p>
                  <h3 className="font-serif text-2xl mt-1">
                    {mode === "Safe" ? "Safe Mode" : "Auto Mode"}
                  </h3>
                </div>
                <StatusBadge tone="bloom">
                  {mode === "Safe" ? "Manual Approval Required" : "Automatic Replies Enabled"}
                </StatusBadge>
              </div>
            </div>

            {/* Save Button */}
            <div className="flex justify-end mt-6">
              <button
                onClick={handleSave}
                disabled={saving || loading}
                className="rounded-full bg-primary text-primary-foreground px-6 py-3 text-sm font-medium transition hover:opacity-90 flex items-center gap-2 disabled:opacity-50"
              >
                {saving && <Loader2 className="size-4 animate-spin" />}
                {saving ? "Saving..." : "Save Settings"}
              </button>
            </div>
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
            <div className="text-xs font-bold uppercase tracking-wider text-bloom mb-1 flex items-center gap-1.5">
              <Bot className="size-3" /> Generated reply · {tone}
            </div>
            <p>{previewReplies[tone as keyof typeof previewReplies] || previewReplies.Warm}</p>
          </div>
        </div>
      </div>
    </>
  );
}
