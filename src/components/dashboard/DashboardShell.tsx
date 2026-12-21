import { ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate, Navigate } from "react-router-dom";
import { PlanNotice } from "@/components/billing/PlanNotice";
import { useAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";
import { apiClient } from "@/lib/api";
import type { ReviewPage } from "@/lib/contracts";
import { LogOut, Menu, X, Search, Bell, AlertTriangle, Loader2, type LucideIcon } from "lucide-react";

export interface NavItem { to: string; label: string; icon: LucideIcon; }

/** Only the newest few that still need a decision; the server counts the others. */
const NOTIFICATIONS = "/reviews/alerts/negative?undecided=true&page_size=5";

function truncate(text: string, max: number) {
  const clean = (text || "").replace(/\s+/g, " ").trim();
  return clean.length > max ? `${clean.slice(0, max).trimEnd()}…` : clean;
}

export function DashboardShell({ items, brandSuffix }: { items: NavItem[]; brandSuffix: string }) {
  const [open, setOpen] = useState(false);
  const { name, logout } = useAuth();
  const nav = useNavigate();

  // The bell and the search are about a user's own reviews, so administrators have neither.
  const isUserDashboard = brandSuffix !== "Admin";

  // null: not loaded, which must not look like "nothing there".
  const [unresolved, setUnresolved] = useState<ReviewPage | null>(null);
  const [bellFailed, setBellFailed] = useState(false);
  const latestRequest = useRef(0);
  const [bellOpen, setBellOpen] = useState(false);
  const bellRef = useRef<HTMLDivElement>(null);

  const refreshNotifications = useCallback(async () => {
    if (!isUserDashboard) return;
    const request = ++latestRequest.current;
    setBellFailed(false);
    try {
      const data = await apiClient<ReviewPage>(NOTIFICATIONS);
      if (request === latestRequest.current) setUnresolved(data);
    } catch {
      // Never surface a toast here: a failing bell must not disturb the dashboard.
      if (request !== latestRequest.current) return;
      setUnresolved(null);
      setBellFailed(true);
    }
  }, [isUserDashboard]);

  // Refresh on every page, when the bell is opened, and whenever the user lands back on the dashboard.
  const { pathname } = useLocation();
  useEffect(() => {
    refreshNotifications();
  }, [refreshNotifications, pathname]);

  useEffect(() => {
    if (!isUserDashboard) return;
    const onFocus = () => refreshNotifications();
    window.addEventListener("focus", onFocus);
    return () => window.removeEventListener("focus", onFocus);
  }, [isUserDashboard, refreshNotifications]);

  // Close on outside click / Escape.
  useEffect(() => {
    if (!bellOpen) return;
    const onPointerDown = (event: PointerEvent) => {
      if (bellRef.current && !bellRef.current.contains(event.target as Node)) setBellOpen(false);
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setBellOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [bellOpen]);

  const goTo = (path: string) => {
    setBellOpen(false);
    nav(path);
  };

  const visible = unresolved?.items ?? [];
  // null for Google reviews, whose number is not available (see
  // backend/app/core/review_metrics.py): then the bell only says that there is something.
  const count = unresolved?.total ?? null;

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
            <span className="font-semibold text-sidebar-foreground">TickReply</span>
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
            <button onClick={async () => { if (await logout()) nav("/"); }} className="p-1.5 hover:bg-secondary rounded-md" title="Sign out">
              <LogOut className="size-4 text-muted-foreground" />
            </button>
          </div>
        </div>
      </aside>

      {open && <div className="fixed inset-0 z-30 bg-foreground/20 lg:hidden" onClick={() => setOpen(false)} />}

      {/* Main */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="sticky top-0 z-20 bg-background/80 backdrop-blur-md border-b border-border h-14 flex items-center px-4 lg:px-8 gap-4">
          <button aria-label="Open menu" className="lg:hidden p-1.5" onClick={() => setOpen(true)}><Menu className="size-5" /></button>
          <div className="flex-1">
            {isUserDashboard && (
              <form
                role="search"
                className="max-w-md relative hidden sm:block"
                onSubmit={(e) => {
                  e.preventDefault();
                  const search = String(new FormData(e.currentTarget).get("search") ?? "").trim();
                  nav(search ? `/app/reviews?search=${encodeURIComponent(search)}` : "/app/reviews");
                }}
              >
                <Search className="size-4 absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
                <input name="search" aria-label="Search all reviews" placeholder="Search reviews…" className="w-full pl-9 pr-3 py-1.5 rounded-lg border border-input bg-background text-sm focus:outline-none focus:ring-2 focus:ring-ring" />
              </form>
            )}
          </div>
          {isUserDashboard && <div className="relative" ref={bellRef}>
            <button
              type="button"
              onClick={() => {
                if (!bellOpen) refreshNotifications();
                setBellOpen(!bellOpen);
              }}
              aria-label={visible.length > 0 ? "Notifications, some need attention" : "Notifications"}
              aria-expanded={bellOpen}
              aria-haspopup="true"
              className="p-1.5 rounded-md hover:bg-secondary relative"
            >
              <Bell className="size-4" />
              {visible.length > 0 && count === null && (
                <span data-testid="bell-dot" className="absolute top-0.5 right-0.5 size-2 rounded-full bg-destructive" />
              )}
              {visible.length > 0 && count !== null && (
                <span className="absolute -top-0.5 -right-0.5 min-w-4 h-4 px-1 rounded-full bg-destructive text-destructive-foreground text-[10px] font-semibold leading-4 text-center">
                  {count > 99 ? "99+" : count}
                </span>
              )}
            </button>

            {bellOpen && (
              <div
                role="dialog"
                aria-label="Notifications"
                className="absolute right-0 mt-2 w-80 max-w-[calc(100vw-2rem)] rounded-lg border border-border bg-background shadow-lg overflow-hidden z-50"
              >
                <div className="flex items-center justify-between px-4 py-2.5 border-b border-border">
                  <span className="text-sm font-semibold">Notifications</span>
                  {visible.length > 0 && count !== null && (
                    <span className="text-xs text-muted-foreground">{count} waiting</span>
                  )}
                </div>

                {bellFailed ? (
                  <div className="px-4 py-6 text-center space-y-1">
                    <div className="text-sm font-medium">Could not load notifications</div>
                    <button type="button" onClick={refreshNotifications} className="text-xs underline text-muted-foreground">Try again</button>
                  </div>
                ) : unresolved === null ? (
                  <div className="flex items-center justify-center gap-2 px-4 py-6 text-sm text-muted-foreground">
                    <Loader2 className="size-4 animate-spin" />
                    Loading…
                  </div>
                ) : visible.length === 0 ? (
                  <div className="px-4 py-6 text-center space-y-0.5">
                    <div className="text-sm font-medium">Nothing needs your attention</div>
                    <div className="text-xs text-muted-foreground">No negative reviews are waiting for you</div>
                  </div>
                ) : (
                  <ul className="max-h-72 overflow-y-auto divide-y divide-border">
                    {visible.map((review) => (
                      <li key={review.id}>
                        <button
                          type="button"
                          onClick={() => goTo(`/app/reviews?review=${review.id}`)}
                          className="w-full text-left px-4 py-3 hover:bg-secondary/60 transition-colors"
                        >
                          <div className="flex items-start gap-2">
                            <AlertTriangle className="size-4 text-destructive shrink-0 mt-0.5" />
                            <div className="min-w-0 flex-1">
                              <div className="flex items-baseline justify-between gap-2">
                                <span className="text-sm font-medium truncate">{review.reviewer_name}</span>
                                <span className="text-xs text-muted-foreground shrink-0">
                                  {review.rating}★
                                </span>
                              </div>
                              <div className="text-xs text-muted-foreground mt-0.5 line-clamp-2">
                                {review.text ? <>&ldquo;{truncate(review.text, 70)}&rdquo;</> : "No written comment"}
                              </div>
                              <div className="text-[11px] font-medium text-destructive mt-1">
                                Needs attention
                              </div>
                            </div>
                          </div>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}

                {visible.length > 0 && (
                  <div className="border-t border-border p-2">
                    <button
                      type="button"
                      onClick={() => goTo("/app/alerts")}
                      className="w-full rounded-md px-3 py-1.5 text-sm font-medium hover:bg-secondary transition-colors"
                    >
                      View all alerts
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>}
        </header>
        <main className="flex-1 p-4 md:p-8 max-w-[1400px] w-full mx-auto">
          {isUserDashboard && <PlanNotice />}
          <Outlet />
        </main>
      </div>
    </div>
  );
}

export function RoleGuard({ role, children }: { role: "user" | "admin"; children: ReactNode }) {
  const { role: currentRole } = useAuth();
  if (!currentRole) return <Navigate to={role === "admin" ? "/admin/login" : "/login"} replace />;
  if (currentRole !== role) return <Navigate to={currentRole === "admin" ? "/admin" : "/app"} replace />;
  return <>{children}</>;
}
