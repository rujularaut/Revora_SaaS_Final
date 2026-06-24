import { createContext, useContext, useState, ReactNode } from "react";

type Role = "owner" | "admin" | null;
interface AuthCtx {
  role: Role;
  name: string;
  login: (role: Exclude<Role, null>, name?: string) => void;
  logout: () => void;
}
const Ctx = createContext<AuthCtx>({ role: null, name: "", login: () => {}, logout: () => {} });

export function AuthProvider({ children }: { children: ReactNode }) {
  const [role, setRole] = useState<Role>(null);
  const [name, setName] = useState("");
  return (
    <Ctx.Provider value={{
      role, name,
      login: (r, n = "Aarav Mehta") => { setRole(r); setName(n); },
      logout: () => { setRole(null); setName(""); },
    }}>
      {children}
    </Ctx.Provider>
  );
}
export const useAuth = () => useContext(Ctx);
