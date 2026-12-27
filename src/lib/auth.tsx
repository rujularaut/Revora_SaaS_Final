import { createContext, useCallback, useContext, useState, useEffect, useRef, ReactNode } from "react";
import { apiClient, ApiRequestError, markSession, SESSION_EXPIRED_EVENT } from "@/lib/api";
import { toast } from "sonner";
import type { SessionResponse, UserProfileResponse, UserRole } from "@/lib/contracts";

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
}

interface AuthCtx {
  user: UserProfile | null;
  /**
   * "checking": the page was just opened and the server has not yet said who is signed in.
   * "unreachable": it could not be asked, so nobody can be shown as signed in or out.
   */
  status: "checking" | "ready" | "unreachable";
  role: Role;
  name: string;
  login: (credentials: { email: string; password: string; rememberMe?: boolean }) => Promise<void>;
  signup: (payload: {
    fullName: string;
    email: string;
    password: string;
    phone: string;
    phoneVerificationToken: string;
    acceptedDocuments: boolean;
    /** Development only, and only works if the backend allows it (DEV_OTP_BYPASS). */
    skipPhoneVerification?: boolean;
    country?: string;
    businessName: string;
    businessCategory?: string;
  }) => Promise<void>;
  /** Ends the session on the server. Resolves to false if that failed: the user is still signed in. */
  logout: () => Promise<boolean>;
  /** The server has already ended the session: only forget it here. */
  forgetSession: () => void;
  refreshUser: () => Promise<void>;
  /** The server replaced the session of this browser, e.g. after a password change. */
  sessionReplaced: () => void;
}

const Ctx = createContext<AuthCtx>({
  user: null,
  status: "ready",
  role: null,
  name: "",
  login: async () => {},
  signup: async () => {},
  logout: async () => true,
  forgetSession: () => {},
  refreshUser: async () => {},
  sessionReplaced: () => {},
});

/**
 * Says that this browser probably has a session, and changes with every sign-in. It holds nothing
 * secret or personal. Without it, every visitor of the public pages would cause a request, and
 * other tabs would not notice a sign-in or sign-out.
 */
const SESSION_MARK = "tickreply_session";

const mark = (active: boolean) => {
  if (active) localStorage.setItem(SESSION_MARK, `${Date.now()}`);
  else localStorage.removeItem(SESSION_MARK);
};

/** Until December 2026 the session and the profile were stored where any script could read them. */
const removeOldSession = () => {
  for (const storage of [localStorage, sessionStorage]) {
    storage.removeItem("revora_token");
    storage.removeItem("revora_user");
  }
};

const toProfile = (user: UserProfileResponse): UserProfile => ({
  id: user.id,
  name: user.full_name,
  email: user.email,
  phone: user.phone,
  country: user.country || "India",
  role: user.role,
  businessName: user.business_name || undefined,
  businessCategory: user.business_category || undefined,
});

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [status, setStatus] = useState<AuthCtx["status"]>(() => (localStorage.getItem(SESSION_MARK) ? "checking" : "ready"));
  const sessionGeneration = useRef(0);

  const role = user?.role || null;
  const name = user?.name || "";

  const forgetSession = useCallback(() => {
    sessionGeneration.current += 1;
    markSession(false);
    setUser(null);
    setStatus("ready");
  }, []);

  /** Ask the server whose session this browser has. */
  const restore = useCallback(async () => {
    const generation = sessionGeneration.current;
    setStatus((current) => (current === "unreachable" ? "checking" : current));
    try {
      const profile = toProfile(await apiClient<UserProfileResponse>("/auth/me"));
      if (generation !== sessionGeneration.current) return;
      markSession(true);
      setUser(profile);
      setStatus("ready");
    } catch (err) {
      if (generation !== sessionGeneration.current) return;
      if (err instanceof ApiRequestError && err.status === 401) {
        mark(false);
        forgetSession();
      } else {
        // Being offline is no reason to sign out.
        setStatus((current) => (current === "checking" ? "unreachable" : current));
      }
    }
  }, [forgetSession]);

  const refreshUser = useCallback(async () => {
    if (localStorage.getItem(SESSION_MARK)) await restore();
  }, [restore]);

  useEffect(() => {
    removeOldSession();
    refreshUser();
  }, [refreshUser]);

  useEffect(() => {
    const onExpired = () => {
      mark(false);
      forgetSession();
      toast.error("Your session has ended. Please sign in again.");
    };
    // The cookie is shared by all tabs, so another tab decides who is signed in here as well.
    const onOtherTab = (event: StorageEvent) => {
      if (event.key !== SESSION_MARK && event.key !== null) return;
      if (localStorage.getItem(SESSION_MARK)) restore();
      else forgetSession();
    };
    window.addEventListener(SESSION_EXPIRED_EVENT, onExpired);
    window.addEventListener("storage", onOtherTab);
    return () => {
      window.removeEventListener(SESSION_EXPIRED_EVENT, onExpired);
      window.removeEventListener("storage", onOtherTab);
    };
  }, [forgetSession, restore]);

  const signedIn = (response: SessionResponse) => {
    sessionGeneration.current += 1;
    markSession(true);
    mark(true);
    setUser(toProfile(response.user));
    setStatus("ready");
  };

  const sessionReplaced = () => {
    sessionGeneration.current += 1;
    markSession(true);
    mark(true);
  };

  const login = async (credentials: { email: string; password: string; rememberMe?: boolean }) => {
    signedIn(
      await apiClient<SessionResponse>("/auth/login", {
        method: "POST",
        data: {
          email: credentials.email.trim().toLowerCase(),
          password: credentials.password,
          remember_me: credentials.rememberMe !== false,
        },
      }),
    );
  };

  const signup = async (payload: {
    fullName: string;
    email: string;
    password: string;
    phone: string;
    phoneVerificationToken: string;
    acceptedDocuments: boolean;
    skipPhoneVerification?: boolean;
    country?: string;
    businessName: string;
    businessCategory?: string;
  }) => {
    // `import.meta.env.DEV` is false in production builds, which removes the bypass from them.
    const skip = import.meta.env.DEV && payload.skipPhoneVerification;
    const res = await apiClient<SessionResponse>(skip ? "/auth/dev-signup" : "/auth/signup", {
      method: "POST",
      data: {
        full_name: payload.fullName.trim(),
        email: payload.email.trim().toLowerCase(),
        password: payload.password,
        phone: payload.phone,
        phone_verification_token: skip ? undefined : payload.phoneVerificationToken,
        accepted_documents: payload.acceptedDocuments,
        country: payload.country || "India",
        business_name: payload.businessName.trim(),
        business_category: payload.businessCategory || "Restaurant",
      },
    });

    signedIn(res);
  };

  const logout = async () => {
    try {
      await apiClient<void>("/auth/logout", { method: "POST" });
    } catch {
      // Only the server can remove the cookie, so do not claim that it is gone.
      toast.error("You could not be signed out. Please check your connection and try again.");
      return false;
    }
    mark(false);
    forgetSession();
    return true;
  };

  return (
    <Ctx.Provider
      value={{
        user,
        status,
        role,
        name,
        login,
        signup,
        logout,
        forgetSession,
        refreshUser,
        sessionReplaced,
      }}
    >
      {children}
    </Ctx.Provider>
  );
}

export const useAuth = () => useContext(Ctx);

