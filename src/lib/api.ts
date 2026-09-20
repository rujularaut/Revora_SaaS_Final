const API_BASE = "http://localhost:8000";

export interface AdminStats {
  total_users: number;
  total_businesses: number;
  active_subscriptions: number;
  monthly_revenue_inr: number;
}

export interface ApiUser {
  id: number;
  email: string;
  full_name: string;
  is_active: boolean;
  created_at: string;
}

export interface ApiBusiness {
  id: number;
  name: string;
  owner_email: string;
  location_count: number;
  subscription_plan: string | null;
  is_active: boolean;
  created_at: string;
}

export interface ApiPlan {
  id: number;
  name: string;
  price_inr: number;
  review_limit: number;
  is_active: boolean;
  created_at: string;
}

export interface ApiCoupon {
  id: number;
  code: string;
  discount_percentage: number;
  max_uses: number;
  current_uses: number;
  is_active: boolean;
  valid_until: string | null;
  created_at: string;
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(options?.headers || {}),
    },
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || "Request failed");
  }
  return res.json();
}

export const api = {
  // Admin stats & data
  getAdminStats: () => request<AdminStats>("/admin/stats"),
  getAdminUsers: () => request<ApiUser[]>("/admin/users"),
  getAdminBusinesses: () => request<ApiBusiness[]>("/admin/businesses"),
  
  // Plans & Coupons
  getPlans: () => request<ApiPlan[]>("/plans"),
  getAdminCoupons: () => request<ApiCoupon[]>("/admin/coupons"),
  createPlan: (data: { name: string; price_inr: number; review_limit: number }) =>
    request<ApiPlan>("/admin/plans", { method: "POST", body: JSON.stringify(data) }),
  createCoupon: (data: { code: string; discount_percentage: number; max_uses: number; valid_until?: string | null }) =>
    request<ApiCoupon>("/admin/coupons", { method: "POST", body: JSON.stringify(data) }),
  validateCoupon: (code: string) =>
    request<{ is_valid: boolean; code: string; discount_percentage: number; reason?: string | null }>(
      `/admin/coupons/${code}/validate`,
      { method: "POST" }
    ),
};
