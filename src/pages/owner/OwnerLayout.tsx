import { DashboardShell, NavItem } from "@/components/dashboard/DashboardShell";
import { LayoutDashboard, Star, MapPin, Bot, FileText, Wand2, Bell, ShieldCheck, MessageSquare, BarChart3, CreditCard, Tag, Settings, LifeBuoy } from "lucide-react";

const items: NavItem[] = [
  { to: "/app", label: "Overview", icon: LayoutDashboard },
  { to: "/app/reviews", label: "Reviews", icon: Star },
  { to: "/app/locations", label: "Locations", icon: MapPin },
  { to: "/app/ai-replies", label: "AI Replies", icon: Bot },
  { to: "/app/templates", label: "Templates", icon: FileText },
  { to: "/app/auto-rules", label: "Auto-Reply Rules", icon: Wand2 },
  { to: "/app/alerts", label: "Negative Alerts", icon: Bell },
  { to: "/app/google", label: "Google Business", icon: ShieldCheck },
  { to: "/app/whatsapp", label: "WhatsApp / SMS", icon: MessageSquare },
  { to: "/app/analytics", label: "Analytics", icon: BarChart3 },
  { to: "/app/billing", label: "Billing & Plans", icon: CreditCard },
  { to: "/app/offers", label: "Offers", icon: Tag },
  { to: "/app/settings", label: "Settings", icon: Settings },
  { to: "/app/support", label: "Support", icon: LifeBuoy },
];

export default function OwnerLayout() {
  return <DashboardShell items={items} brandSuffix="Owner" />;
}
