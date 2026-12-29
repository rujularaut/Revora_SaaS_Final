import { useState, useEffect } from "react";
import { PageHeader } from "@/components/dashboard/StatCard";
import { Link } from "react-router-dom";
import { Bot, Sparkles, Loader2, RotateCw } from "lucide-react";
import { apiClient } from "@/lib/api";
import { messageOf } from "@/hooks/use-load";
import { toast } from "sonner";

const tones = ["Warm", "Casual", "Formal", "Professional", "Friendly", "Apologetic", "Premium"];
const langs = ["English", "Auto-detect"];

interface AiSettings {
  default_tone?: string;
  language_preference?: string;
  custom_instructions?: string;
}

export default function AIReplies() {
  const [tone, setTone] = useState("Warm");
  const [lang, setLang] = useState("Auto-detect");
  const [instructions, setInstructions] = useState(
    "Always thank customers warmly, keep replies concise, and mention our business name."
  );
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  // Dynamic live preview generator state
  const [previewReview, setPreviewReview] = useState("The ambience was incredible and food was delicious! Service was very attentive.");
  const [preview, setPreview] = useState<{ text: string; tone: string; lang: string; status: string } | null>(null);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [generatingPreview, setGeneratingPreview] = useState(false);

  useEffect(() => {
    const fetchSettings = async () => {
      try {
        setLoading(true);
        const data = await apiClient<AiSettings>("/settings/ai");
        if (data) {
          if (data.default_tone) setTone(data.default_tone);
          if (data.language_preference) setLang(data.language_preference);
          if (data.custom_instructions) setInstructions(data.custom_instructions);
        }
      } catch (err) {
        toast.error(messageOf(err));
      } finally {
        setLoading(false);
      }
    };
    fetchSettings();
  }, []);

  const generatePreview = async () => {
    setGeneratingPreview(true);
    setPreviewError(null);
    try {
      const res = await apiClient<{ generated_draft: string; ai_status: string }>("/settings/ai/preview", {
        method: "POST",
        data: {
          tone,
          review_text: previewReview,
          reviewer_name: "Example Customer",
          rating: 5,
          custom_instructions: instructions,
          language_preference: lang,
        },
      });
      setPreview({ text: res.generated_draft, tone, lang, status: res.ai_status });
    } catch (err) {
      setPreview(null);
      setPreviewError(messageOf(err));
    } finally {
      setGeneratingPreview(false);
    }
  };

  const handleSave = async () => {
    setSaving(true);
    try {
      await apiClient("/settings/ai", {
        method: "PUT",
        data: {
          default_tone: tone,
          custom_instructions: instructions,
          language_preference: lang,
        },
      });
      toast.success("AI settings saved.");
    } catch (err) {
      toast.error(messageOf(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <>
      <PageHeader
        title="AI Voice & Tone Setup"
        subtitle="How AI should sound when it drafts a reply for you. Google review drafts are limited to the configured pilot and are never published automatically."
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
              Special instructions for every AI draft (e.g. mention brand tagline, offering a phone number for grievances).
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
              <h3 className="font-serif text-xl font-semibold">Approval</h3>
              <p className="text-xs text-muted-foreground mt-1">
                You decide on every draft. For a single location you can turn on automatic approval of manually added reviews with
                4 or 5 stars, under <Link to="/app/google" className="underline">Google Business</Link>. Nothing is published to Google yet.
              </p>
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
              <span className="text-xs font-bold uppercase tracking-wider text-primary">Preview</span>
            </div>
          </div>

          <div className="space-y-1">
            <label className="text-[11px] font-medium text-muted-foreground">Example review:</label>
            <textarea
              rows={2}
              value={previewReview}
              onChange={(e) => setPreviewReview(e.target.value)}
              className="w-full text-xs p-2 rounded-xl border border-input bg-background focus:outline-none"
            />
          </div>

          <button
            onClick={generatePreview}
            disabled={generatingPreview || loading || !previewReview.trim()}
            className="rounded-full border border-border px-4 py-2 text-xs font-semibold hover:bg-muted transition flex items-center gap-2 disabled:opacity-50"
          >
            <RotateCw className={`size-3.5 ${generatingPreview ? "animate-spin text-primary" : ""}`} />
            {generatingPreview ? "Writing..." : "Write a preview"}
          </button>

          {previewError && <p role="alert" className="text-xs text-destructive">{previewError}</p>}
          {preview?.status === "unavailable" && !generatingPreview && (
            <p role="status" className="rounded-2xl border border-border p-4 text-xs text-muted-foreground">
              No preview {preview.lang === "Auto-detect" ? "in the language of this review" : `in ${preview.lang}`} right now: AI is
              not available, and the standard templates are only in English. Your settings are not affected. Please try again later.
            </p>
          )}
          {preview && preview.status !== "unavailable" && !generatingPreview && (
            <div className="rounded-2xl border border-primary/20 bg-primary/5 p-4 text-xs space-y-2">
              <div className="text-[10px] font-bold uppercase tracking-wider text-primary flex items-center gap-1.5">
                <Bot className="size-3.5" /> {preview.status === "fallback" ? "Standard template (English)" : `AI draft (${preview.tone} tone)`}
              </div>
              <p className="text-foreground/90 italic leading-relaxed">&ldquo;{preview.text}&rdquo;</p>
              {preview.status === "fallback" && <p className="text-muted-foreground">AI is not available right now, so this is not an AI draft.</p>}
            </div>
          )}

          <p className="text-[11px] text-muted-foreground leading-normal">
            Written for the example above with the settings on this page, also if they are not saved yet.
          </p>
        </div>
      </div>
    </>
  );
}
