import type { ManualSource, ReviewResponse } from "@/lib/contracts";

export const MANUAL_SOURCES: Record<ManualSource, string> = {
  in_person: "In person",
  phone: "Phone call",
  email: "Email",
  message: "Chat or text message",
  feedback_form: "Feedback form or survey",
  other: "Another way (not Google)",
};

/** One wording for where a review is from, on every page. */
/** Google's limit for a reply, which the server applies. It counts UTF-8 bytes, not characters. */
export const MAX_REPLY_BYTES = 4096;
export const replyBytes = (text: string) => new TextEncoder().encode(text.trim()).length;

export const sourceLabel = (review: ReviewResponse) => (review.from_google ? "Google" : "Added manually");

const ENGINES: Record<string, string> = { gemini: "Gemini", live_openai: "OpenAI" };

/** Who wrote `ai_draft`. A template must never look like the work of an AI. */
export function draftLabel(review: ReviewResponse) {
  if (review.ai_status === "fallback") return "Standard template (AI was not available)";
  if (review.ai_status !== "generated") return "Suggested reply";
  return `AI draft by ${ENGINES[review.ai_engine ?? ""] ?? "AI"}`;
}
