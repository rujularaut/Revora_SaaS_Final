import { ReactNode, useState } from "react";
import { Link, NavLink, Outlet, useNavigate, Navigate } from "react-router-dom";
import { useAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";
import { LogOut, Menu, X, Search, Bell } from "lucide-react";

export interface NavItem { to: string; label: string; icon: any; }

export function DashboardShell({ items, brandSuffix }: { items: NavItem[]; brandSuffix: string }) {
  const [open, setOpen] = useState(false);
  const { name, logout } = useAuth();
  const nav = useNavigate();
  return (
    <div className="min-h-screen bg-background flex">
      {/* Sidebar */}
      <aside className={cn(
        "fixed lg:sticky top-0 left-0 z-40 h-screen w-64 bg-sidebar border-r border-sidebar-border flex flex-col transition-transform",
        open ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
      )}>
        <div className="p-5 border-b border-sidebar-border flex items-center justify-between">
          <Link to="/" className="flex items-center gap-2">
            <span className="size-2.5 rounded-full bg-bloom" />
            <span className="font-semibold text-sidebar-foreground">Revora</span>
            <span className="text-xs italic font-serif text-muted-foreground">{brandSuffix}</span>
          </Link>
          <button className="lg:hidden p-1" onClick={() => setOpen(false)}><X className="size-4" /></button>
        </div>
        <nav className="flex-1 overflow-y-auto p-3 space-y-0.5">
          {items.map(item => (
            <NavLink
              key={item.to}
              to={item.to}
              end
              onClick={() => setOpen(false)}
              className={({ isActive }) => cn(
                "flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors",
                isActive
                  ? "bg-secondary text-foreground font-medium"
                  : "text-sidebar-foreground/70 hover:bg-sidebar-accent hover:text-sidebar-foreground"
              )}
            >
              <item.icon className="size-4 shrink-0" />
              <span>{item.label}</span>
            </NavLink>
          ))}
        </nav>
        <div className="p-3 border-t border-sidebar-border">
          <div className="flex items-center gap-3 px-3 py-2">
            <div className="size-8 rounded-full bg-bloom-soft text-bloom grid place-items-center text-xs font-semibold">
              {name ? name.split(" ").map(n => n[0]).join("").slice(0, 2).toUpperCase() : "U"}
            </div>
            <div className="flex-1 min-w-0">
              <div className="text-sm font-medium truncate">{name || "User"}</div>
              <div className="text-xs text-muted-foreground truncate">{brandSuffix === "Admin" ? "Administrator" : "User"}</div>
            </div>
            <button onClick={() => { logout(); nav("/"); }} className="p-1.5 hover:bg-secondary rounded-md" title="Sign out">
              <LogOut className="size-4 text-muted-foreground" />
            </button>
          </div>
        </div>
      </aside>

      {open && <div className="fixed inset-0 z-30 bg-foreground/20 lg:hidden" onClick={() => setOpen(false)} />}

      {/* Main */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="sticky top-0 z-20 bg-background/80 backdrop-blur-md border-b border-border h-14 flex items-center px-4 lg:px-8 gap-4">
          <button className="lg:hidden p-1.5" onClick={() => setOpen(true)}><Menu className="size-5" /></button>
          <div className="flex-1 max-w-md relative hidden sm:block">
            <Search className="size-4 absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
            <input placeholder="Search reviews, locations, customers…" className="w-full pl-9 pr-3 py-1.5 rounded-lg border border-input bg-background text-sm focus:outline-none focus:ring-2 focus:ring-ring" />
          </div>
          <button className="p-1.5 rounded-md hover:bg-secondary relative">
            <Bell className="size-4" />
            <span className="absolute top-1 right-1 size-1.5 rounded-full bg-destructive" />
          </button>
        </header>
        <main className="flex-1 p-4 md:p-8 max-w-[1400px] w-full mx-auto"><Outlet /></main>
      </div>
    </div>
  );
}

export function RoleGuard({ role, children }: { role: "user" | "admin"; children: ReactNode }) {
  const { role: currentRole, token } = useAuth();
  if (!token || !currentRole) return <Navigate to={role === "admin" ? "/admin/login" : "/login"} replace />;
  if (currentRole !== role) return <Navigate to={currentRole === "admin" ? "/admin" : "/app"} replace />;
  return <>{children}</>;
}
