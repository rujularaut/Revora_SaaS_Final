import { useState } from "react";
import { Bot, CheckCircle2, Loader2, Pencil, SkipForward, Sparkles, Star, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { messageOf } from "@/hooks/use-load";
import { ALERT_DELIVERY, deliveryNote } from "@/lib/alert-delivery";
import { apiClient } from "@/lib/api";
import type { ReviewResponse } from "@/lib/contracts";
import { AT_GOOGLE, NOT_PUBLISHED, REPLY_STAGES } from "@/lib/reply-stage";
import { MANUAL_SOURCES, MAX_REPLY_BYTES, draftLabel, replyBytes, sourceLabel } from "@/lib/reviews";

const linkClass = "text-xs text-muted-foreground inline-flex items-center gap-1 disabled:opacity-50";

function replyLabel(review: ReviewResponse) {
  if (!review.ai_draft) return "Your reply";
  return review.reply_stage === "EDITED" ? "Your approved reply" : draftLabel(review);
}

const Fact = ({ label, value }: { label: string; value: string }) => (
  <div>
    <dt className="text-muted-foreground">{label}</dt>
    <dd className="font-medium break-words">{value}</dd>
  </div>
);

interface ReviewDetailProps {
  review: ReviewResponse;
  onClose: () => void;
  /** Something was saved, so what the inbox shows is out of date. */
  onChanged: () => void;
  onEdit: () => void;
}

/** One review. The parent gives it a key, so that another review starts with its own draft. */
export function ReviewDetail({ review: opened, onClose, onChanged, onEdit }: ReviewDetailProps) {
  const [review, setReview] = useState(opened);
  const [draftText, setDraftText] = useState(opened.final_reply_text || opened.ai_draft || "");
  const [busy, setBusy] = useState<"decision" | "draft" | "delete" | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const stage = REPLY_STAGES[review.reply_stage];
  const noDraft = review.ai_status === "failed" && !review.ai_draft;
  const bytes = replyBytes(draftText);
  const tooLong = bytes > MAX_REPLY_BYTES;

  const run = async (kind: "decision" | "draft" | "delete", action: () => Promise<void>) => {
    setBusy(kind);
    try {
      await action();
    } catch (err) {
      toast.error(messageOf(err));
    } finally {
      setBusy(null);
    }
  };

  const decide = (decision: "APPROVE" | "SKIP") =>
    run("decision", async () => {
      const text = draftText.trim();
      const action = decision === "SKIP" ? "SKIP" : text === (review.ai_draft || "").trim() ? "YES" : "EDIT";
      await apiClient(`/reviews/${review.id}/action`, {
        method: "PUT",
        data: action === "SKIP" ? { action } : { action, reply_text: text },
      });
      if (action === "SKIP") {
        toast.info(review.from_google && review.ai_draft ? "AI draft rejected." : "Review skipped.");
      } else {
        toast.success("Reply approved and saved in TickReply.", {
          description: review.from_google ? NOT_PUBLISHED : undefined,
        });
      }
      onChanged();
      onClose();
    });

  const suggestAnother = () =>
    run("draft", async () => {
      const updated = await apiClient<ReviewResponse>(`/reviews/${review.id}/regenerate-ai`, { method: "POST" });
      setDraftText(updated.ai_draft);
      setReview(updated);
      toast.success("New suggestion written by AI.");
      onChanged();
    });

  const remove = () =>
    run("delete", async () => {
      await apiClient(`/reviews/${review.id}`, { method: "DELETE" });
      toast.success("Review deleted.");
      onChanged();
      onClose();
    });

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto rounded-3xl p-6">
        <DialogHeader>
          <DialogTitle className="font-serif text-xl flex flex-wrap items-center gap-3 pr-6">
            Review
            <span className="flex items-center gap-1 text-sm font-semibold font-sans">
              <Star className="size-4 fill-amber-400 text-amber-400" /> {review.rating}
            </span>
            <StatusBadge tone={stage.tone} className="font-sans">
              {stage.label}
            </StatusBadge>
          </DialogTitle>
          <DialogDescription className="text-left">{stage.note}</DialogDescription>
        </DialogHeader>

        <div className="p-4 rounded-2xl bg-muted/40 border border-border/80 space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-x-4 text-xs">
            <span className="font-semibold text-foreground">{review.reviewer_name}</span>
            <span className="text-muted-foreground">
              {review.review_date} · {review.location_name}
            </span>
          </div>
          <p className="text-sm text-foreground/90 leading-relaxed whitespace-pre-wrap break-words">
            {review.text || <span className="italic text-muted-foreground">No written comment.</span>}
          </p>
        </div>

        <dl className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs">
          <Fact label="Source" value={sourceLabel(review)} />
          {review.manual_source && <Fact label="Received" value={MANUAL_SOURCES[review.manual_source]} />}
          {review.added_at && <Fact label="Added to TickReply" value={new Date(review.added_at).toLocaleDateString()} />}
          {review.google_synced_at && <Fact label="Last seen on Google" value={new Date(review.google_synced_at).toLocaleString()} />}
        </dl>
        {review.whatsapp_alert && (
          <p className="text-xs text-muted-foreground">
            <span className="font-medium text-foreground">{ALERT_DELIVERY[review.whatsapp_alert.status].label}.</span>{" "}
            {deliveryNote(review.whatsapp_alert)}
          </p>
        )}

        {!review.from_google && (
          <div className="flex gap-4">
            <button onClick={onEdit} disabled={busy !== null} className={`${linkClass} hover:text-foreground`}>
              <Pencil className="size-3" /> Change review
            </button>
            <button onClick={() => setConfirmDelete(true)} disabled={busy !== null} className={`${linkClass} hover:text-destructive`}>
              <Trash2 className="size-3" /> Delete review
            </button>
          </div>
        )}

        {review.google_reply_text && (
          <div className="p-4 rounded-2xl border border-border/80 space-y-1">
            <div className="text-xs font-semibold text-muted-foreground">
              {review.reply_stage === "REJECTED" ? "Reply that Google rejected" : "Reply at Google"}
            </div>
            <p className="text-sm whitespace-pre-wrap break-words">{review.google_reply_text}</p>
            {review.google_reply_violation && (
              <p className="text-xs text-destructive">
                Google&apos;s reason: {review.google_reply_violation.replace(/_/g, " ").toLowerCase()}
              </p>
            )}
          </div>
        )}

        {!AT_GOOGLE.includes(review.reply_stage) && (
          <>
            <div className="space-y-2">
              {noDraft && (
                <p role="alert" className="rounded-xl border border-destructive/30 bg-destructive/5 p-3 text-xs">
                  AI could not write a reply. The review is saved; try again, or write the reply yourself.
                </p>
              )}
              <div className="flex flex-wrap items-center justify-between gap-2">
                <label htmlFor="reply" className="text-xs font-semibold text-muted-foreground flex items-center gap-1.5">
                  <Bot className="size-4 text-primary" /> {replyLabel(review)}
                </label>
                {review.from_google && !review.ai_suggestions_available ? (
                  <span className="text-xs text-muted-foreground">AI suggestions are not available for Google reviews</span>
                ) : (
                  <button
                    onClick={suggestAnother}
                    disabled={busy !== null}
                    className="text-xs text-primary hover:underline flex items-center gap-1 disabled:opacity-50"
                  >
                    <Sparkles className={`size-3 ${busy === "draft" ? "animate-spin" : ""}`} />
                    {busy === "draft"
                      ? "Writing..."
                      : noDraft
                        ? "Try again with AI"
                        : review.from_google
                          ? review.ai_draft ? "Regenerate AI draft" : "Generate AI draft"
                          : review.ai_draft ? "Regenerate AI draft" : "Suggest a reply with AI"}
                  </button>
                )}
              </div>
              <textarea
                id="reply"
                rows={4}
                aria-invalid={tooLong}
                aria-describedby="reply-length"
                value={draftText}
                onChange={(e) => setDraftText(e.target.value)}
                placeholder="Write a reply..."
                className="w-full p-3 rounded-2xl border border-input bg-background text-sm focus:outline-none focus:ring-2 focus:ring-primary"
              />
              <p id="reply-length" role={tooLong ? "alert" : undefined} className={`text-xs ${tooLong ? "text-destructive" : "text-muted-foreground"}`}>
                {bytes.toLocaleString("en")} of {MAX_REPLY_BYTES.toLocaleString("en")} bytes
                {tooLong && ". This is too long for Google. Emoji and non-English letters count as several bytes."}
              </p>
              {review.ai_draft && review.ai_status === "generated" && review.ai_generated_at && (
                <p className="text-xs text-muted-foreground">
                  Written {new Date(review.ai_generated_at).toLocaleString()}
                  {review.ai_model && ` with ${review.ai_model}`}. Please check it before you approve.
                </p>
              )}
              <p className="text-xs text-muted-foreground">
                Approving saves the reply in TickReply. {review.from_google && NOT_PUBLISHED}
              </p>
            </div>

            <div className="flex flex-wrap items-center justify-end gap-2 pt-2 border-t border-border">
              <button
                onClick={() => decide("SKIP")}
                disabled={busy !== null}
                className="px-4 py-2 rounded-full border border-border text-xs font-medium hover:bg-muted transition text-muted-foreground flex items-center gap-1 disabled:opacity-50"
              >
                <SkipForward className="size-3" /> {review.from_google && review.ai_draft ? "Reject draft" : "Skip"}
              </button>
              <button
                onClick={() => decide("APPROVE")}
                disabled={busy !== null || !draftText.trim() || tooLong}
                className="px-5 py-2 rounded-full bg-primary text-primary-foreground text-xs font-semibold hover:opacity-90 transition flex items-center gap-1.5 shadow-sm disabled:opacity-50"
              >
                {busy === "decision" ? <Loader2 className="size-3.5 animate-spin" /> : <CheckCircle2 className="size-3.5" />}
                Approve reply
              </button>
            </div>
          </>
        )}

        <AlertDialog open={confirmDelete} onOpenChange={(open) => busy === null && setConfirmDelete(open)}>
          <AlertDialogContent>
            <AlertDialogHeader>
              <AlertDialogTitle>Delete this review?</AlertDialogTitle>
              <AlertDialogDescription>
                The review of {review.reviewer_name} and its reply are deleted for good. It still counts towards the reviews of the
                month in which you added it.
              </AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogCancel disabled={busy !== null}>Keep it</AlertDialogCancel>
              <button
                onClick={remove}
                disabled={busy !== null}
                className="rounded-md bg-destructive text-destructive-foreground px-4 py-2 text-sm font-medium disabled:opacity-50"
              >
                {busy === "delete" ? "Deleting..." : "Delete"}
              </button>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>
      </DialogContent>
    </Dialog>
  );
}
