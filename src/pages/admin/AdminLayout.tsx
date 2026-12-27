import { DashboardShell, NavItem, RoleGuard } from "@/components/dashboard/DashboardShell";
import { LayoutDashboard, Users, Star, CreditCard, Tag, Bot, MessageSquare, ShieldCheck, FileBarChart, LifeBuoy, ScrollText, Settings } from "lucide-react";

const items: NavItem[] = [
  { to: "/admin", label: "Overview", icon: LayoutDashboard },
  { to: "/admin/customers", label: "Customers & locations", icon: Users },
  { to: "/admin/payments", label: "Payments", icon: CreditCard },
  { to: "/admin/commercial", label: "Plans & coupons", icon: Tag },
  { to: "/admin/ai-usage", label: "AI Usage", icon: Bot },
  { to: "/admin/google-health", label: "Google Sync Health", icon: ShieldCheck },
  { to: "/admin/reports", label: "Reports", icon: FileBarChart },
  { to: "/admin/support", label: "Support", icon: LifeBuoy },
  { to: "/admin/audit-log", label: "Audit Log", icon: ScrollText },
  { to: "/admin/settings", label: "Settings", icon: Settings },
];

export default function AdminLayout() {
  return <RoleGuard role="admin"><DashboardShell items={items} brandSuffix="Admin" /></RoleGuard>;
}
