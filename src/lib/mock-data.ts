export type Sentiment = "Positive" | "Neutral" | "Negative";
export type ReplyStatus = "Posted" | "Pending" | "Failed" | "Skipped" | "Waiting";
export type OwnerAction = "YES" | "EDIT" | "SKIP" | "Pending";

export interface Review {
  id: string;
  reviewer: string;
  avatar: string;
  rating: number;
  text: string;
  location: string;
  date: string;
  sentiment: Sentiment;
  aiDraft: string;
  ownerAction: OwnerAction;
  replyStatus: ReplyStatus;
  business?: string;
}

export interface Location {
  id: string;
  name: string;
  address: string;
  city: string;
  country: string;
  rating: number;
  totalReviews: number;
  pendingReplies: number;
  negativeReviews: number;
  autoReplyMode: "Safe" | "Balanced" | "Auto";
  whatsapp: string;
  status: "Connected" | "Needs Reconnect" | "Sync Failed";
}

// All datasets start completely EMPTY. No dummy data will be shown unless created in the DB.
export const mockReviews: Review[] = [];

export const mockLocations: Location[] = [];

export const mockOffers: Array<{ code: string; discount: string; validTill: string; plan: string }> = [];

export const mockPlans: Array<{
  name: string;
  priceINR: number;
  priceUSD: number;
  locations: number;
  reviewsPerMonth: number;
  features: string[];
  highlight?: boolean;
}> = [];

export const reviewsTrend: Array<{ week: string; reviews: number; replies: number; negative: number }> = [];

export const ratingDistribution: Array<{ rating: string; count: number }> = [];

export const adminUsers: Array<any> = [];

export const adminPayments: Array<any> = [];

export const revenueTrend: Array<{ month: string; razorpay: number }> = [];

export const userGrowth: Array<{ month: string; users: number }> = [];

export const planDistribution: Array<{ name: string; value: number }> = [];
