import type { ReplyStage } from "@/lib/contracts";

/** One wording for every page. "Posted" is only for what TickReply published and Google confirmed. */
export const REPLY_STAGES: Record<ReplyStage, { label: string; tone: string; note: string }> = {
  WAITING: { label: "Waiting for you", tone: "pending", note: "No decision yet." },
  EDITING: { label: "Being edited", tone: "pending", note: "You chose EDIT on WhatsApp. We are waiting for your text." },
  APPROVED: { label: "Approved, not published", tone: "bloom", note: "The reply is saved in TickReply. It is not on Google." },
  EDITED: { label: "Own reply approved, not published", tone: "bloom", note: "Your reply is saved in TickReply. It is not on Google." },
  SKIPPED: { label: "Skipped", tone: "skipped", note: "You chose not to reply." },
  UNCONFIRMED: { label: "Pending at Google", tone: "pending", note: "Google has not confirmed the reply yet, so it may not be public." },
  REPLIED_ON_GOOGLE: { label: "Has a reply on Google", tone: "neutral", note: "This reply is public. It was not published by TickReply." },
  PUBLISHED: { label: "Posted", tone: "posted", note: "Published by TickReply and confirmed by Google." },
  REJECTED: { label: "Rejected by Google", tone: "failed", note: "Google rejected the reply. It is not public." },
  FAILED: { label: "Not published", tone: "failed", note: "Publishing failed. The reply is not on Google." },
};

/** Something still has to be decided by the user. */
export const NEEDS_DECISION: ReplyStage[] = ["WAITING", "EDITING", "REJECTED", "FAILED"];

/** A reply is at Google already; a decision in TickReply would not change it. */
export const AT_GOOGLE: ReplyStage[] = ["PUBLISHED", "REPLIED_ON_GOOGLE", "UNCONFIRMED"];

export const NOT_PUBLISHED = "Publishing to Google is not available yet, so you have to post it there yourself.";
