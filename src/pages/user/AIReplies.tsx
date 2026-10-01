import { useState, useEffect } from "react";
import { PageHeader } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { Bot, Sparkles, ShieldCheck, Zap, Loader2, RotateCw } from "lucide-react";
import { apiClient } from "@/lib/api";
import { toast } from "sonner";

const tones = ["Warm", "Casual", "Formal", "Professional", "Friendly", "Apologetic", "Premium"];
const langs = ["English", "Auto-detect"];
const modes = [
  {
    k: "Safe",
    icon: ShieldCheck,
    t: "Safe Mode",
    d: "Every AI generated reply requires your approval before posting to Google.",
  },
  {
    k: "Auto",
    icon: Zap,
    t: "Auto Mode",
    d: "Automatically publishes replies to 4-5★ reviews while holding negative reviews for approval.",
  },
];

export default function AIReplies() {
  const [tone, setTone] = useState("Warm");
  const [lang, setLang] = useState("Auto-detect");
  const [mode, setMode] = useState("Safe");
  const [instructions, setInstructions] = useState(
    "Always thank customers warmly, keep replies concise, and mention our business name."
  );
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  // Dynamic live preview generator state
  const [previewReview, setPreviewReview] = useState("The ambience was incredible and food was delicious! Service was very attentive.");
  const [generatedDraft, setGeneratedDraft] = useState<string>("");
  const [generatingPreview, setGeneratingPreview] = useState(false);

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

  const generateDynamicPreview = async (selectedTone = tone) => {
    setGeneratingPreview(true);
    try {
      const res = await apiClient<any>("/settings/ai/preview", {
        method: "POST",
        data: {
          tone: selectedTone,
          review_text: previewReview,
          reviewer_name: "Rahul Sharma",
          rating: 5,
          custom_instructions: instructions,
          language_preference: lang,
        },
      });
      setGeneratedDraft(res.generated_draft);
    } catch {
      // Fallback
      setGeneratedDraft(`Thank you for your review, Rahul! We are delighted you had a great experience.`);
    } finally {
      setGeneratingPreview(false);
    }
  };

  useEffect(() => {
    if (!loading) {
      generateDynamicPreview(tone);
    }
  }, [tone, loading]);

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
      toast.success("AI voice and automation settings saved in PostgreSQL!");
    } catch (err: any) {
      toast.error(err.message || "Failed to save AI settings");
    } finally {
      setSaving(false);
    }
  };

  return (
    <>
      <PageHeader
        title="AI Voice & Tone Setup"
        subtitle="Fine-tune your brand's AI persona, auto-reply rules, and prompt parameters."
      />

      <div className="grid lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-5">
          {/* Tone Selector */}
          <div className="card-soft p-6">
            <h3 className="font-serif text-xl mb-1 font-semibold">Brand Tone & Voice</h3>
            <p className="text-xs text-muted-foreground mb-4">
              Select the default tone AI should apply when drafting replies.
            </p>
            <div className="flex flex-wrap gap-2">
              {tones.map((t) => (
                <button
                  key={t}
                  onClick={() => setTone(t)}
                  className={`rounded-full px-4 py-2 text-xs font-semibold transition ${
                    tone === t
                      ? "bg-primary text-primary-foreground shadow-sm"
                      : "border border-border hover:bg-muted text-muted-foreground hover:text-foreground"
                  }`}
                >
                  {t}
                </button>
              ))}
            </div>
          </div>

          {/* Custom Business Instructions */}
          <div className="card-soft p-6">
            <h3 className="font-serif text-xl mb-1 font-semibold">Custom Business Prompt Directives</h3>
            <p className="text-xs text-muted-foreground mb-3">
              Special instructions injected into every AI reply generation (e.g. mention brand tagline, offering a phone number for grievances).
            </p>
            <textarea
              rows={3}
              value={instructions}
              onChange={(e) => setInstructions(e.target.value)}
              placeholder="e.g. Always thank the customer by name, mention our chef's specials, and maintain a polite tone."
              className="w-full rounded-2xl border border-input bg-background p-3 text-xs focus:outline-none focus:ring-2 focus:ring-primary"
            />
          </div>

          {/* Language Preference */}
          <div className="card-soft p-6">
            <h3 className="font-serif text-xl mb-1 font-semibold">Language Preference</h3>
            <p className="text-xs text-muted-foreground mb-3">
              Detect customer review language and reply in the same language automatically.
            </p>
            <div className="flex flex-wrap gap-2">
              {langs.map((l) => (
                <button
                  key={l}
                  onClick={() => setLang(l)}
                  className={`rounded-full px-4 py-2 text-xs font-semibold transition ${
                    lang === l
                      ? "bg-primary text-primary-foreground shadow-sm"
                      : "border border-border hover:bg-muted text-muted-foreground hover:text-foreground"
                  }`}
                >
                  {l}
                </button>
              ))}
            </div>
          </div>

          {/* Automation Mode */}
          <div className="card-soft p-6 space-y-4">
            <div>
              <h3 className="font-serif text-xl font-semibold">Automation Engine Mode</h3>
              <p className="text-xs text-muted-foreground">
                Control auto-publishing safety parameters.
              </p>
            </div>

            <div className="grid md:grid-cols-2 gap-4">
              {modes.map((m) => (
                <button
                  key={m.k}
                  type="button"
                  onClick={() => setMode(m.k)}
                  className={`text-left p-5 rounded-2xl border transition-all ${
                    mode === m.k ? "border-primary bg-primary/[0.03] ring-1 ring-primary shadow-sm" : "border-border hover:bg-muted/40"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <m.icon className="size-6 text-primary" />
                    {mode === m.k && <StatusBadge tone="paid">Active</StatusBadge>}
                  </div>
                  <h4 className="mt-3 font-serif text-lg font-semibold text-foreground">{m.t}</h4>
                  <p className="mt-1 text-xs text-muted-foreground leading-relaxed">{m.d}</p>
                </button>
              ))}
            </div>

            <div className="flex justify-end pt-2">
              <button
                onClick={handleSave}
                disabled={saving || loading}
                className="rounded-full bg-primary text-primary-foreground px-6 py-2.5 text-xs font-semibold transition hover:opacity-90 flex items-center gap-2 disabled:opacity-50 shadow-sm"
              >
                {saving && <Loader2 className="size-3.5 animate-spin" />}
                {saving ? "Saving..." : "Save AI Settings"}
              </button>
            </div>
          </div>
        </div>

        {/* Live AI Preview Side Panel */}
        <div className="card-soft p-6 h-fit space-y-4 lg:sticky lg:top-20 border border-border/80">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Sparkles className="size-4 text-primary" />
              <span className="text-xs font-bold uppercase tracking-wider text-primary">Live AI Preview</span>
            </div>
            <button
              onClick={() => generateDynamicPreview(tone)}
              disabled={generatingPreview}
              className="text-muted-foreground hover:text-foreground transition p-1"
              title="Regenerate Preview"
            >
              <RotateCw className={`size-3.5 ${generatingPreview ? "animate-spin text-primary" : ""}`} />
            </button>
          </div>

          <div className="space-y-1">
            <label className="text-[11px] font-medium text-muted-foreground">Test Review Input:</label>
            <textarea
              rows={2}
              value={previewReview}
              onChange={(e) => setPreviewReview(e.target.value)}
              className="w-full text-xs p-2 rounded-xl border border-input bg-background focus:outline-none"
            />
          </div>

          <div className="rounded-2xl border border-primary/20 bg-primary/5 p-4 text-xs space-y-2">
            <div className="text-[10px] font-bold uppercase tracking-wider text-primary flex items-center gap-1.5">
              <Bot className="size-3.5" /> Generated Output ({tone} Tone)
            </div>
            {generatingPreview ? (
              <div className="flex items-center gap-2 py-4 text-muted-foreground">
                <Loader2 className="size-4 animate-spin text-primary" />
                <span>Running AI prompt engine...</span>
              </div>
            ) : (
              <p className="text-foreground/90 italic leading-relaxed">
                "{generatedDraft || "Thank you for visiting! We appreciate your kind feedback."}"
              </p>
            )}
          </div>

          <p className="text-[11px] text-muted-foreground leading-normal">
            This preview simulates the actual response draft your customers will receive based on your active tone and prompt directives.
          </p>
        </div>
      </div>
    </>
  );
}
