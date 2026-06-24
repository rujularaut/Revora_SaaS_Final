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

export const mockReviews: Review[] = [
  { id: "r1", reviewer: "Eleanor Vance", avatar: "EV", rating: 5, text: "The attention to detail during my visit was exceptional. The staff anticipated my needs before I even voiced them.", location: "Glow Salon — Pune", date: "2h ago", sentiment: "Positive", aiDraft: "Dear Eleanor, we are delighted to hear our team made your visit memorable. Anticipating our guests' needs is at the heart of our service philosophy.", ownerAction: "Pending", replyStatus: "Waiting" },
  { id: "r2", reviewer: "Marcus Theron", avatar: "MT", rating: 4, text: "Fast service and the team really understood our complex requirements. Will be returning.", location: "Bloom Café — Mumbai", date: "5h ago", sentiment: "Positive", aiDraft: "Hi Marcus, thank you for the feedback. We're thrilled our team handled things with the speed you expected.", ownerAction: "YES", replyStatus: "Posted" },
  { id: "r3", reviewer: "Anita Desai", avatar: "AD", rating: 1, text: "Very bad service, had to wait 1 hour for my appointment. Staff was rude and unprofessional.", location: "Glow Salon — Pune", date: "1d ago", sentiment: "Negative", aiDraft: "Hi Anita, we're truly sorry for the experience you had. This is not the standard we hold ourselves to. Our manager will reach out personally.", ownerAction: "Pending", replyStatus: "Pending" },
  { id: "r4", reviewer: "Julian Thorne", avatar: "JT", rating: 4, text: "The atmosphere was refined, though wait time for the main course was longer than anticipated.", location: "Bloom Café — Mumbai", date: "2d ago", sentiment: "Neutral", aiDraft: "Dear Julian, thank you for your kind words and honest feedback. We are working on streamlining our service flow.", ownerAction: "EDIT", replyStatus: "Posted" },
  { id: "r5", reviewer: "Priya Menon", avatar: "PM", rating: 5, text: "Best experience! Highly recommend.", location: "Vital Clinic — Bengaluru", date: "3d ago", sentiment: "Positive", aiDraft: "Thank you so much, Priya! We're grateful for your kind words.", ownerAction: "YES", replyStatus: "Posted" },
  { id: "r6", reviewer: "Rahul Shah", avatar: "RS", rating: 2, text: "Trainer was not attentive. Expected better for the price.", location: "Forge Gym — Delhi", date: "3d ago", sentiment: "Negative", aiDraft: "Hi Rahul, we apologize for falling short. Our head trainer would like to make this right — please expect a call.", ownerAction: "Pending", replyStatus: "Waiting" },
  { id: "r7", reviewer: "Sara Iyer", avatar: "SI", rating: 5, text: "", location: "Glow Salon — Pune", date: "4d ago", sentiment: "Positive", aiDraft: "Thank you for the 5-star rating, Sara! We appreciate you.", ownerAction: "YES", replyStatus: "Posted" },
  { id: "r8", reviewer: "Devansh Kapoor", avatar: "DK", rating: 3, text: "Decent place. Could be better.", location: "Bloom Café — Mumbai", date: "5d ago", sentiment: "Neutral", aiDraft: "Thanks for the feedback, Devansh. We'd love to know how we can improve next time.", ownerAction: "SKIP", replyStatus: "Skipped" },
];

export const mockLocations: Location[] = [
  { id: "l1", name: "Glow Salon — Pune", address: "12 FC Road", city: "Pune", country: "India", rating: 4.6, totalReviews: 312, pendingReplies: 4, negativeReviews: 6, autoReplyMode: "Balanced", whatsapp: "+91 98xxx 12345", status: "Connected" },
  { id: "l2", name: "Bloom Café — Mumbai", address: "Bandra West", city: "Mumbai", country: "India", rating: 4.4, totalReviews: 528, pendingReplies: 8, negativeReviews: 12, autoReplyMode: "Auto", whatsapp: "+91 98xxx 22221", status: "Connected" },
  { id: "l3", name: "Vital Clinic — Bengaluru", address: "Indiranagar 100ft Rd", city: "Bengaluru", country: "India", rating: 4.8, totalReviews: 198, pendingReplies: 1, negativeReviews: 2, autoReplyMode: "Safe", whatsapp: "+91 98xxx 33312", status: "Needs Reconnect" },
  { id: "l4", name: "Forge Gym — Delhi", address: "GK-1 M Block", city: "Delhi", country: "India", rating: 4.1, totalReviews: 142, pendingReplies: 5, negativeReviews: 9, autoReplyMode: "Balanced", whatsapp: "+91 98xxx 99001", status: "Sync Failed" },
];

export const mockTemplates = [
  { id: "t1", name: "Five-star Thanks", category: "5-star happy customer", tone: "Warm", uses: 248, active: true },
  { id: "t2", name: "Polite Acknowledge", category: "4-star positive review", tone: "Professional", uses: 121, active: true },
  { id: "t3", name: "Neutral Response", category: "Neutral review", tone: "Friendly", uses: 84, active: true },
  { id: "t4", name: "Sincere Apology", category: "1–2 star complaint", tone: "Apologetic", uses: 62, active: true },
  { id: "t5", name: "Service Delay Sorry", category: "Delayed service complaint", tone: "Apologetic", uses: 33, active: true },
  { id: "t6", name: "Staff Behavior Reply", category: "Staff behavior complaint", tone: "Formal", uses: 18, active: false },
  { id: "t7", name: "Food Quality Reply", category: "Food quality complaint", tone: "Apologetic", uses: 27, active: true },
  { id: "t8", name: "No-text Rating Thanks", category: "No-text rating-only review", tone: "Casual", uses: 156, active: true },
];

export const mockOffers = [
  { code: "WELCOME50", discount: "50% off first month", validTill: "Dec 31", plan: "Any" },
  { code: "FIRSTMONTH99", discount: "₹99 first month", validTill: "Dec 31", plan: "Starter" },
  { code: "DIWALI30", discount: "30% off annual", validTill: "Nov 15", plan: "Growth" },
  { code: "SALON20", discount: "20% off", validTill: "Mar 30", plan: "Any" },
  { code: "CLINICSTART", discount: "₹500 off", validTill: "Jun 30", plan: "Pro" },
];

export const mockPlans = [
  { name: "Starter", priceINR: 499, priceUSD: 9, locations: 1, reviewsPerMonth: 50, features: ["Basic templates", "Manual approval", "Email support"], highlight: false },
  { name: "Growth", priceINR: 999, priceUSD: 19, locations: 3, reviewsPerMonth: 200, features: ["Negative alerts", "Auto-reply rules", "Monthly reports", "WhatsApp approvals"], highlight: true },
  { name: "Pro", priceINR: 1999, priceUSD: 39, locations: 10, reviewsPerMonth: 500, features: ["Advanced analytics", "Custom templates", "Team access", "Priority support"], highlight: false },
];

export const reviewsTrend = [
  { week: "W1", reviews: 32, replies: 28, negative: 3 },
  { week: "W2", reviews: 41, replies: 38, negative: 5 },
  { week: "W3", reviews: 38, replies: 36, negative: 2 },
  { week: "W4", reviews: 52, replies: 47, negative: 6 },
  { week: "W5", reviews: 48, replies: 45, negative: 4 },
  { week: "W6", reviews: 61, replies: 58, negative: 7 },
];

export const ratingDistribution = [
  { rating: "5★", count: 412 },
  { rating: "4★", count: 184 },
  { rating: "3★", count: 62 },
  { rating: "2★", count: 28 },
  { rating: "1★", count: 19 },
];

// Admin mock data
export const adminUsers = [
  { id: "u1", name: "Aarav Mehta", email: "aarav@glowsalon.in", phone: "+91 98xxx 12345", country: "India", signup: "Mar 12, 2025", plan: "Growth", payment: "Paid", connected: true, locations: 2, lastActive: "2h ago", status: "Active" },
  { id: "u2", name: "Sara Iyer", email: "sara@bloomcafe.com", phone: "+91 98xxx 22221", country: "India", signup: "Feb 28, 2025", plan: "Pro", payment: "Paid", connected: true, locations: 5, lastActive: "20m ago", status: "Active" },
  { id: "u3", name: "Devansh Kapoor", email: "dev@vitalclinic.in", phone: "+91 98xxx 33312", country: "India", signup: "Apr 03, 2025", plan: "Starter", payment: "Trial", connected: false, locations: 0, lastActive: "1d ago", status: "Trial" },
  { id: "u4", name: "Helen Park", email: "helen@parkhotels.co", phone: "+1 415-555-0188", country: "USA", signup: "Jan 18, 2025", plan: "Pro", payment: "Paid", connected: true, locations: 8, lastActive: "5h ago", status: "Active" },
  { id: "u5", name: "Rahul Shah", email: "rahul@forgegym.in", phone: "+91 98xxx 99001", country: "India", signup: "Apr 15, 2025", plan: "Growth", payment: "Failed", connected: true, locations: 1, lastActive: "3d ago", status: "Suspended" },
  { id: "u6", name: "Priya Menon", email: "priya@menonstores.com", phone: "+91 98xxx 88112", country: "India", signup: "Mar 22, 2025", plan: "Starter", payment: "Cancelled", connected: false, locations: 0, lastActive: "12d ago", status: "Cancelled" },
];

export const adminPayments = [
  { id: "p1", customer: "Aarav Mehta", business: "Glow Salon", plan: "Growth", amount: 999, currency: "INR", provider: "Razorpay", status: "Paid", offer: "WELCOME50", date: "Apr 24, 2025", next: "May 24, 2025" },
  { id: "p2", customer: "Sara Iyer", business: "Bloom Café", plan: "Pro", amount: 1999, currency: "INR", provider: "Razorpay", status: "Paid", offer: "—", date: "Apr 20, 2025", next: "May 20, 2025" },
  { id: "p3", customer: "Helen Park", business: "Park Hotels", plan: "Pro", amount: 39, currency: "USD", provider: "Stripe", status: "Paid", offer: "—", date: "Apr 18, 2025", next: "May 18, 2025" },
  { id: "p4", customer: "Rahul Shah", business: "Forge Gym", plan: "Growth", amount: 999, currency: "INR", provider: "Razorpay", status: "Failed", offer: "—", date: "Apr 22, 2025", next: "—" },
  { id: "p5", customer: "Devansh Kapoor", business: "Vital Clinic", plan: "Starter", amount: 499, currency: "INR", provider: "Razorpay", status: "Refunded", offer: "FIRSTMONTH99", date: "Apr 02, 2025", next: "—" },
];

export const revenueTrend = [
  { month: "Nov", razorpay: 184000, stripe: 92000 },
  { month: "Dec", razorpay: 212000, stripe: 108000 },
  { month: "Jan", razorpay: 248000, stripe: 124000 },
  { month: "Feb", razorpay: 286000, stripe: 142000 },
  { month: "Mar", razorpay: 332000, stripe: 168000 },
  { month: "Apr", razorpay: 401000, stripe: 198000 },
];

export const userGrowth = [
  { month: "Nov", users: 142 }, { month: "Dec", users: 198 }, { month: "Jan", users: 261 },
  { month: "Feb", users: 342 }, { month: "Mar", users: 438 }, { month: "Apr", users: 562 },
];

export const planDistribution = [
  { name: "Starter", value: 218 },
  { name: "Growth", value: 248 },
  { name: "Pro", value: 96 },
];
