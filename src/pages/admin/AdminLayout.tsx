import { DashboardShell, NavItem } from "@/components/dashboard/DashboardShell";
import { LayoutDashboard, Users, Building2, MapPin, Star, CreditCard, Repeat, Tag, Bot, MessageSquare, ShieldCheck, Package, FileBarChart, LifeBuoy, Settings } from "lucide-react";

const items: NavItem[] = [
  { to: "/admin", label: "Overview", icon: LayoutDashboard },
  { to: "/admin/users", label: "Users", icon: Users },
  { to: "/admin/businesses", label: "Businesses", icon: Building2 },
  { to: "/admin/locations", label: "Locations", icon: MapPin },
  { to: "/admin/reviews", label: "Reviews Monitor", icon: Star },
  { to: "/admin/payments", label: "Payments", icon: CreditCard },
  { to: "/admin/subscriptions", label: "Subscriptions", icon: Repeat },
  { to: "/admin/coupons", label: "Offers & Coupons", icon: Tag },
  { to: "/admin/ai-usage", label: "AI Usage", icon: Bot },
  { to: "/admin/whatsapp-logs", label: "WhatsApp/SMS Logs", icon: MessageSquare },
  { to: "/admin/google-health", label: "Google Sync Health", icon: ShieldCheck },
  { to: "/admin/plans", label: "Plans", icon: Package },
  { to: "/admin/reports", label: "Reports", icon: FileBarChart },
  { to: "/admin/support", label: "Support", icon: LifeBuoy },
  { to: "/admin/settings", label: "Settings", icon: Settings },
];

export default function AdminLayout() {
  return <DashboardShell items={items} brandSuffix="Admin" />;
}
