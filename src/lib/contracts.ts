export type UserRole = "user" | "admin";
export type UserAction = "Pending" | "YES" | "EDIT" | "SKIP";
export type ReplyStatus = "Waiting" | "Posted" | "Pending" | "Skipped" | "Failed" | "Approved" | "Editing" | "Edited";

/** Canonical review lifecycle shown on the dashboard. */
export type ActionStatus = "WAITING" | "APPROVED" | "EDITING" | "EDITED" | "SKIPPED";

/** Where the reply is, as calculated by the server. See lib/reply-stage.ts for the wording. */
export type ReplyStage = ActionStatus | "UNCONFIRMED" | "REPLIED_ON_GOOGLE" | "PUBLISHED" | "REJECTED" | "FAILED";

/** Review retrieval is supported; publishing replies to Google remains disabled. */
export type GooglePostingStatus = "NOT_CONNECTED" | "NOT_AVAILABLE" | "PENDING" | "POSTED" | "FAILED";

/** The action the user chose over WhatsApp (null when handled in the dashboard). */
export type WhatsAppAction = "YES" | "EDIT" | "SKIP";

export interface ApiError {
  detail: string;
  code: string;
  fields?: unknown;
}

export interface UserProfileResponse {
  id: number;
  full_name: string;
  email: string;
  phone?: string | null;
  country?: string | null;
  role: UserRole;
  business_name?: string | null;
  business_category?: string | null;
}

/** The session itself is only in the cookie of this answer. */
export interface SessionResponse {
  user: UserProfileResponse;
}

/** One entry of the permanent record of administrator actions. */
export interface AuditEntry {
  id: number;
  occurred_at: string;
  actor_id: number | null;
  actor_email: string | null;
  action: string;
  target_type: string | null;
  target_id: string | null;
  outcome: "success" | "unchanged" | "refused" | "failed";
}

export interface GoogleStatus {
  configured: boolean;
  status: "not_connected" | "connected" | "needs_reconnect";
  /** False when the status could not be confirmed with Google just now. */
  verified: boolean;
  testing_mode: boolean;
  google_email?: string | null;
  connected_at?: string | null;
  last_verified_at?: string | null;
  refresh_token_expires_at?: string | null;
  /** True only when the server allows synchronization for this account. */
  review_sync_available?: boolean;
  links: GoogleLink[];
}

export interface GoogleLink {
  location_id: number;
  location_name: string;
  google_location: string;
  google_title: string;
  in_plan?: boolean;
  review_sync_available?: boolean;
  /** The latest synchronization of its reviews. */
  reviews_sync_state?: "never" | "running" | "succeeded" | "partial" | "failed";
  /** When one last succeeded, also if a later one failed. */
  reviews_synced_at?: string | null;
  reviews_sync_error?: string | null;
}

export interface GoogleReviewSyncResult {
  location_id: number;
  started_at: string;
  finished_at: string;
  total: number;
  created: number;
  updated: number;
  unchanged: number;
  skipped: number;
  skipped_reason?: "REVIEW_LIMIT_REACHED" | null;
  not_returned: number;
  not_imported: number;
}

export interface GoogleAccount {
  name: string;
  display_name: string;
}

export interface GoogleLocation {
  name: string;
  title: string;
  address: string;
  city: string;
}

export interface LocationSummary {
  id: number;
  name: string;
  /** False: paused, because the plan covers fewer locations. */
  in_plan?: boolean;
}

/** How feedback that was added manually reached the business. Google is not one of them. */
export type ManualSource = "in_person" | "phone" | "email" | "message" | "feedback_form" | "other";

/** What is known about the WhatsApp message about a review. See lib/alert-delivery.ts for the wording. */
export interface AlertDelivery {
  status: "queued" | "accepted" | "delivered" | "failed" | "unknown" | "not_sent";
  /** Why it was "not_sent". */
  reason?: string | null;
  at?: string | null;
}

export interface WhatsAppSettingsResponse {
  phone_number?: string | null;
  channel?: string;
  alert_template?: string | null;
  /** The customer agreed to alerts on this number. */
  alerts_enabled: boolean;
  /** False: the server sends no messages at the moment, whatever the customer chose. */
  alerts_available: boolean;
}

/** One page of the inbox, or of the alerts. */
export interface ReviewPage {
  items: ReviewResponse[];
  page: number;
  page_size: number;
  has_next: boolean;
  /** null: not available, because Google reviews are among them. */
  total: number | null;
}

export interface ReviewResponse {
  id: number;
  reviewer_name: string;
  avatar_initials: string;
  rating: number;
  text: string;
  review_date: string;
  /** null: not available, as for every Google review. */
  sentiment: string | null;
  ai_draft: string;
  user_action: UserAction;
  reply_status: ReplyStatus;
  final_reply_text?: string | null;
  location_id: number;
  location_name?: string | null;
  business_id: number;
  ai_suggestions_available?: boolean;

  // WhatsApp YES / EDIT / SKIP approval flow.
  whatsapp_action?: WhatsAppAction | null;
  action_status?: ActionStatus;
  google_posting_status?: GooglePostingStatus;
  edited_reply?: string | null;
  from_google?: boolean;
  reply_stage: ReplyStage;
  /** The reply that was found on Google, whoever wrote it. */
  google_reply_text?: string | null;
  /** Google's reason, if it rejected the reply. */
  google_reply_violation?: string | null;
  google_synced_at?: string | null;
  /** null: from Google, or added before this was asked. */
  manual_source?: ManualSource | null;
  /** YYYY-MM-DD, as entered. */
  manual_date?: string | null;
  added_at?: string | null;
  /**
   * Of `ai_draft`. "generated": written by AI. "failed": there is none, because AI could not write it.
   * "fallback": a standard template, which earlier versions used in that case.
   */
  ai_status?: "generated" | "failed" | "fallback" | null;
  /** Who wrote it: "gemini", or "live_openai". */
  ai_engine?: string | null;
  ai_model?: string | null;
  ai_generated_at?: string | null;
  /** null: there was none. */
  whatsapp_alert?: AlertDelivery | null;
}