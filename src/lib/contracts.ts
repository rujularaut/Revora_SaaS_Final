export type UserRole = "user" | "admin";
export type UserAction = "Pending" | "YES" | "EDIT" | "SKIP";
export type ReplyStatus = "Waiting" | "Posted" | "Pending" | "Skipped" | "Failed" | "Approved" | "Editing" | "Edited";

/** Canonical review lifecycle shown on the dashboard. */
export type ActionStatus = "WAITING" | "APPROVED" | "EDITING" | "EDITED" | "SKIPPED";

/**
 * Google Business Profile is not integrated yet, so the backend only ever writes
 * NOT_CONNECTED. "POSTED" is reserved for when that API actually exists.
 */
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
  current_plan_slug?: string | null;
  billing_cycle?: string | null;
  subscription_status?: string | null;
  subscription_renews_at?: string | null;
}

export interface TokenResponse {
  access_token: string;
  token_type: "bearer";
  user: UserProfileResponse;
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
  links: { location_id: number; location_name: string; google_location: string; google_title: string }[];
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
}

export interface ReviewResponse {
  id: number;
  reviewer_name: string;
  avatar_initials: string;
  rating: number;
  text: string;
  review_date: string;
  sentiment: string;
  ai_draft: string;
  user_action: UserAction;
  reply_status: ReplyStatus;
  final_reply_text?: string | null;
  location_id: number;
  location_name?: string | null;
  business_id: number;

  // WhatsApp YES / EDIT / SKIP approval flow.
  whatsapp_action?: WhatsAppAction | null;
  action_status?: ActionStatus;
  google_posting_status?: GooglePostingStatus;
  edited_reply?: string | null;
}