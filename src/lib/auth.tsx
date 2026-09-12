import { createContext, useContext, useState, useEffect, ReactNode } from "react";
import { apiClient } from "@/lib/api";

export type Role = "user" | "admin" | null;

export interface UserProfile {
  id: number;
  name: string;
  email: string;
  role: Role;
  businessName?: string;
  businessCategory?: string;
}

interface AuthCtx {
  user: UserProfile | null;
  token: string | null;
  role: Role;
  name: string;
  login: (credentials: { email: string; password: string }) => Promise<void>;
  signup: (payload: {
    fullName: string;
    email: string;
    password: string;
    phone?: string;
    country?: string;
    businessName: string;
    businessCategory?: string;
  }) => Promise<void>;
  logout: () => void;
}

const Ctx = createContext<AuthCtx>({
  user: null,
  token: null,
  role: null,
  name: "",
  login: async () => {},
  signup: async () => {},
  logout: () => {},
});

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(() => {
    const savedUser = localStorage.getItem("revora_user");
    return savedUser ? JSON.parse(savedUser) : null;
  });

  const [token, setToken] = useState<string | null>(() => {
    return localStorage.getItem("revora_token");
  });

  const role = user?.role || null;
  const name = user?.name || "";

  useEffect(() => {
    if (token) {
      apiClient<any>("/auth/me")
        .then((res) => {
          const profile: UserProfile = {
            id: res.id,
            name: res.full_name,
            email: res.email,
            role: res.role,
            businessName: res.business_name,
            businessCategory: res.business_category,
          };
          setUser(profile);
          localStorage.setItem("revora_user", JSON.stringify(profile));
        })
        .catch(() => {
          logout();
        });
    }
  }, [token]);

  const login = async (credentials: { email: string; password: string }) => {
    const res = await apiClient<any>("/auth/login", {
      method: "POST",
      data: credentials,
    });

    const profile: UserProfile = {
      id: res.user.id,
      name: res.user.full_name,
      email: res.user.email,
      role: res.user.role,
      businessName: res.user.business_name,
      businessCategory: res.user.business_category,
    };

    setToken(res.access_token);
    setUser(profile);
    localStorage.setItem("revora_token", res.access_token);
    localStorage.setItem("revora_user", JSON.stringify(profile));
  };

  const signup = async (payload: {
    fullName: string;
    email: string;
    password: string;
    phone?: string;
    country?: string;
    businessName: string;
    businessCategory?: string;
  }) => {
    const res = await apiClient<any>("/auth/signup", {
      method: "POST",
      data: {
        full_name: payload.fullName,
        email: payload.email,
        password: payload.password,
        phone: payload.phone || null,
        country: payload.country || "India",
        business_name: payload.businessName,
        business_category: payload.businessCategory || "Restaurant",
      },
    });

    const profile: UserProfile = {
      id: res.user.id,
      name: res.user.full_name,
      email: res.user.email,
      role: res.user.role,
      businessName: res.user.business_name,
      businessCategory: res.user.business_category,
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
      }}
    >
      {children}
    </Ctx.Provider>
  );
}

export const useAuth = () => useContext(Ctx);
