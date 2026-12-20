import { createContext, useContext, useState, useEffect, ReactNode } from "react";
import { apiClient, SESSION_EXPIRED_EVENT } from "@/lib/api";
import { toast } from "sonner";
import type { TokenResponse, UserProfileResponse, UserRole } from "@/lib/contracts";

export type Role = UserRole | null;

export interface UserProfile {
  id: number;
  name: string;
  email: string;
  phone?: string | null;
  country?: string | null;
  role: Role;
  businessName?: string;
  businessCategory?: string;
  currentPlanSlug?: string;
  billingCycle?: string;
  subscriptionStatus?: string;
  subscriptionRenewsAt?: string;
}

interface AuthCtx {
  user: UserProfile | null;
  token: string | null;
  role: Role;
  name: string;
  login: (credentials: { email: string; password: string; rememberMe?: boolean }) => Promise<void>;
  signup: (payload: {
    fullName: string;
    email: string;
    password: string;
    phone: string;
    phoneVerificationToken: string;
    /** Development only, and only works if the backend allows it (DEV_OTP_BYPASS). */
    skipPhoneVerification?: boolean;
    country?: string;
    businessName: string;
    businessCategory?: string;
  }) => Promise<void>;
  logout: () => void;
  refreshUser: () => Promise<void>;
  updateUserLocal: (updated: Partial<UserProfile>) => void;
  /** Continue the current session with a new token, e.g. after a password change. */
  replaceToken: (token: string) => void;
}

const Ctx = createContext<AuthCtx>({
  user: null,
  token: null,
  role: null,
  name: "",
  login: async () => {},
  signup: async () => {},
  logout: () => {},
  refreshUser: async () => {},
  updateUserLocal: () => {},
  replaceToken: () => {},
});

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(() => {
    const savedUser = localStorage.getItem("revora_user") || sessionStorage.getItem("revora_user");
    return savedUser ? JSON.parse(savedUser) : null;
  });

  const [token, setToken] = useState<string | null>(() => {
    return localStorage.getItem("revora_token") || sessionStorage.getItem("revora_token");
  });

  const role = user?.role || null;
  const name = user?.name || "";

  const refreshUser = async () => {
    const currentToken = token || localStorage.getItem("revora_token") || sessionStorage.getItem("revora_token");
    if (!currentToken) return;

    try {
      const res = await apiClient<any>("/auth/me");
      const profile: UserProfile = {
        id: res.id,
        name: res.full_name,
        email: res.email,
        phone: res.phone,
        country: res.country || "India",
        role: res.role,
        businessName: res.business_name,
        businessCategory: res.business_category,
        currentPlanSlug: res.current_plan_slug || "starter",
        billingCycle: res.billing_cycle || "monthly",
        subscriptionStatus: res.subscription_status || "active",
        subscriptionRenewsAt: res.subscription_renews_at,
      };
      setUser(profile);
      if (localStorage.getItem("revora_token")) {
        localStorage.setItem("revora_user", JSON.stringify(profile));
      } else {
        sessionStorage.setItem("revora_user", JSON.stringify(profile));
      }
    } catch {
      // An expired session is handled by the listener below. Being offline is no reason to sign out.
    }
  };

  const updateUserLocal = (updated: Partial<UserProfile>) => {
    setUser((prev) => {
      if (!prev) return null;
      const next = { ...prev, ...updated };
      if (localStorage.getItem("revora_token")) {
        localStorage.setItem("revora_user", JSON.stringify(next));
      } else {
        sessionStorage.setItem("revora_user", JSON.stringify(next));
      }
      return next;
    });
  };

  useEffect(() => {
    if (token) {
      refreshUser();
    }
  }, [token]);

  useEffect(() => {
    const onExpired = () => {
      logout();
      toast.error("Your session has ended. Please sign in again.");
    };
    window.addEventListener(SESSION_EXPIRED_EVENT, onExpired);
    return () => window.removeEventListener(SESSION_EXPIRED_EVENT, onExpired);
  }, []);

  const replaceToken = (next: string) => {
    (localStorage.getItem("revora_token") ? localStorage : sessionStorage).setItem("revora_token", next);
    setToken(next);
  };

  const login = async (credentials: { email: string; password: string; rememberMe?: boolean }) => {
    // Purge any stale tokens/users from both storages to prevent cross-account contamination
    localStorage.removeItem("revora_token");
    localStorage.removeItem("revora_user");
    sessionStorage.removeItem("revora_token");
    sessionStorage.removeItem("revora_user");

    const res = await apiClient<TokenResponse>("/auth/login", {
      method: "POST",
      data: {
        email: credentials.email.trim().toLowerCase(),
        password: credentials.password,
      },
    });

    const profile: UserProfile = {
      id: res.user.id,
      name: res.user.full_name,
      email: res.user.email,
      phone: res.user.phone,
      country: res.user.country || "India",
      role: res.user.role,
      businessName: res.user.business_name,
      businessCategory: res.user.business_category,
      currentPlanSlug: res.user.current_plan_slug || "starter",
      billingCycle: res.user.billing_cycle || "monthly",
      subscriptionStatus: res.user.subscription_status || "active",
      subscriptionRenewsAt: res.user.subscription_renews_at || undefined,
    };

    setToken(res.access_token);
    setUser(profile);

    const storage = credentials.rememberMe !== false ? localStorage : sessionStorage;
    storage.setItem("revora_token", res.access_token);
    storage.setItem("revora_user", JSON.stringify(profile));
  };

  const signup = async (payload: {
    fullName: string;
    email: string;
    password: string;
    phone: string;
    phoneVerificationToken: string;
    skipPhoneVerification?: boolean;
    country?: string;
    businessName: string;
    businessCategory?: string;
  }) => {
    // Purge any stale tokens/users from both storages to prevent cross-account contamination
    localStorage.removeItem("revora_token");
    localStorage.removeItem("revora_user");
    sessionStorage.removeItem("revora_token");
    sessionStorage.removeItem("revora_user");

    // `import.meta.env.DEV` is false in production builds, which removes the bypass from them.
    const skip = import.meta.env.DEV && payload.skipPhoneVerification;
    const res = await apiClient<TokenResponse>(skip ? "/auth/dev-signup" : "/auth/signup", {
      method: "POST",
      data: {
        full_name: payload.fullName.trim(),
        email: payload.email.trim().toLowerCase(),
        password: payload.password,
        phone: payload.phone,
        phone_verification_token: skip ? undefined : payload.phoneVerificationToken,
        country: payload.country || "India",
        business_name: payload.businessName.trim(),
        business_category: payload.businessCategory || "Restaurant",
      },
    });

    const profile: UserProfile = {
      id: res.user.id,
      name: res.user.full_name,
      email: res.user.email,
      phone: res.user.phone,
      country: res.user.country || "India",
      role: res.user.role,
      businessName: res.user.business_name,
      businessCategory: res.user.business_category,
      currentPlanSlug: res.user.current_plan_slug || "starter",
      billingCycle: res.user.billing_cycle || "monthly",
      subscriptionStatus: res.user.subscription_status || "trial",
      subscriptionRenewsAt: res.user.subscription_renews_at || undefined,
    };

    setToken(res.access_token);
    setUser(profile);
    localStorage.setItem("revora_token", res.access_token);
    localStorage.setItem("revora_user", JSON.stringify(profile));
  };

  const logout = () => {
    setUser(null);
    setToken(null);
    localStorage.removeItem("revora_token");
    localStorage.removeItem("revora_user");
    sessionStorage.removeItem("revora_token");
    sessionStorage.removeItem("revora_user");
  };

  return (
    <Ctx.Provider
      value={{
        user,
        token,
        role,
        name,
        login,
        signup,
        logout,
        refreshUser,
        updateUserLocal,
        replaceToken,
      }}
    >
      {children}
    </Ctx.Provider>
  );
}

export const useAuth = () => useContext(Ctx);

