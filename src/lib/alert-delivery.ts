import type { AlertDelivery } from "@/lib/contracts";

interface Wording {
  label: string;
  tone: string;
  note: string;
}

/**
 * One wording for what became of a WhatsApp alert. Only "delivered" says that it arrived:
 * WhatsApp confirmed that. See backend/app/core/whatsapp_outbox.py.
 */
export const ALERT_DELIVERY: Record<AlertDelivery["status"], Wording> = {
  queued: { label: "WhatsApp alert waiting", tone: "pending", note: "The WhatsApp alert has not been sent yet." },
  accepted: {
    label: "Handed to WhatsApp",
    tone: "neutral",
    note: "WhatsApp accepted the alert. It has not confirmed that it arrived.",
  },
  delivered: { label: "WhatsApp alert delivered", tone: "positive", note: "WhatsApp confirmed that the alert arrived." },
  failed: { label: "WhatsApp alert failed", tone: "failed", note: "The WhatsApp alert did not arrive. Please decide here." },
  unknown: {
    label: "WhatsApp alert unconfirmed",
    tone: "pending",
    note: "We do not know whether the WhatsApp alert was sent. We do not repeat it, so that you never get it twice.",
  },
  not_sent: { label: "No WhatsApp alert", tone: "neutral", note: "The WhatsApp alert was not sent." },
};

const WHY_NOT_SENT: Record<string, string> = {
  OPTED_OUT: "WhatsApp alerts were turned off, or the number was changed, before it was sent.",
  ALREADY_HANDLED: "The review was already decided before the WhatsApp alert was sent.",
  NOT_NEGATIVE: "The review was changed and is no longer negative, so no WhatsApp alert was sent.",
  NOT_IN_PLAN: "Your plan did not cover this location when the WhatsApp alert was due.",
  TOO_OLD: "The WhatsApp alert could not be sent within a day, so it was not sent at all.",
};

export function deliveryNote({ status, reason }: AlertDelivery) {
  return (status === "not_sent" && WHY_NOT_SENT[reason ?? ""]) || ALERT_DELIVERY[status].note;
}
