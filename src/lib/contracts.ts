export type UserRole = "user" | "admin";
export type UserAction = "Pending" | "YES" | "EDIT" | "SKIP";
export type ReplyStatus = "Waiting" | "Posted" | "Pending" | "Skipped" | "Failed";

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
}