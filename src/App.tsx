import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Route, Routes, Navigate } from "react-router-dom";
import { Toaster as Sonner } from "@/components/ui/sonner";
import { Toaster } from "@/components/ui/toaster";
import { TooltipProvider } from "@/components/ui/tooltip";
import { AuthProvider } from "@/lib/auth";
import NotFound from "./pages/NotFound.tsx";

import MarketingLayout from "@/components/marketing/MarketingLayout";
import Home from "@/pages/marketing/Home";
import HowItWorks from "@/pages/marketing/HowItWorks";
import Features from "@/pages/marketing/Features";
import WhoItsFor from "@/pages/marketing/WhoItsFor";
import About from "@/pages/marketing/About";
import Contact from "@/pages/marketing/Contact";

import Login from "@/pages/auth/Login";
import Signup from "@/pages/auth/Signup";
import ForgotPassword from "@/pages/auth/ForgotPassword";
import AdminLogin from "@/pages/auth/AdminLogin";

import OwnerLayout from "@/pages/owner/OwnerLayout";
import Overview from "@/pages/owner/Overview";
import Reviews from "@/pages/owner/Reviews";
import Locations from "@/pages/owner/Locations";
import AIReplies from "@/pages/owner/AIReplies";
import Templates from "@/pages/owner/Templates";
import AutoRules from "@/pages/owner/AutoRules";
import Alerts from "@/pages/owner/Alerts";
import GoogleProfile from "@/pages/owner/GoogleProfile";
import WhatsAppSettings from "@/pages/owner/WhatsAppSettings";
import Analytics from "@/pages/owner/Analytics";
import Billing from "@/pages/owner/Billing";
import Offers from "@/pages/owner/Offers";
import Settings from "@/pages/owner/Settings";
import Support from "@/pages/owner/Support";

import AdminLayout from "@/pages/admin/AdminLayout";
import AdminOverview from "@/pages/admin/AdminOverview";
import AdminUsers from "@/pages/admin/AdminUsers";
import AdminPayments from "@/pages/admin/AdminPayments";
import {
  AdminBusinesses, AdminLocations, AdminReviewsMonitor, AdminSubscriptions, AdminCoupons,
  AdminAIUsage, AdminWhatsAppLogs, AdminGoogleHealth, AdminPlans, AdminReports, AdminSupport, AdminSettings,
} from "@/pages/admin/AdminPages";

const queryClient = new QueryClient();

const App = () => (
  <QueryClientProvider client={queryClient}>
    <TooltipProvider>
      <Toaster />
      <Sonner />
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route element={<MarketingLayout />}>
              <Route path="/" element={<Home />} />
              <Route path="/how-it-works" element={<HowItWorks />} />
              <Route path="/features" element={<Features />} />
              <Route path="/who-its-for" element={<WhoItsFor />} />
              <Route path="/about" element={<About />} />
              <Route path="/contact" element={<Contact />} />
            </Route>

            <Route path="/login" element={<Login />} />
            <Route path="/signup" element={<Signup />} />
            <Route path="/forgot-password" element={<ForgotPassword />} />
            <Route path="/admin/login" element={<AdminLogin />} />

            <Route path="/app" element={<OwnerLayout />}>
              <Route index element={<Overview />} />
              <Route path="reviews" element={<Reviews />} />
              <Route path="locations" element={<Locations />} />
              <Route path="ai-replies" element={<AIReplies />} />
              <Route path="templates" element={<Templates />} />
              <Route path="auto-rules" element={<AutoRules />} />
              <Route path="alerts" element={<Alerts />} />
              <Route path="google" element={<GoogleProfile />} />
              <Route path="whatsapp" element={<WhatsAppSettings />} />
              <Route path="analytics" element={<Analytics />} />
              <Route path="billing" element={<Billing />} />
              <Route path="offers" element={<Offers />} />
              <Route path="settings" element={<Settings />} />
              <Route path="support" element={<Support />} />
            </Route>

            <Route path="/admin" element={<AdminLayout />}>
              <Route index element={<AdminOverview />} />
              <Route path="users" element={<AdminUsers />} />
              <Route path="businesses" element={<AdminBusinesses />} />
              <Route path="locations" element={<AdminLocations />} />
              <Route path="reviews" element={<AdminReviewsMonitor />} />
              <Route path="payments" element={<AdminPayments />} />
              <Route path="subscriptions" element={<AdminSubscriptions />} />
              <Route path="coupons" element={<AdminCoupons />} />
              <Route path="ai-usage" element={<AdminAIUsage />} />
              <Route path="whatsapp-logs" element={<AdminWhatsAppLogs />} />
              <Route path="google-health" element={<AdminGoogleHealth />} />
              <Route path="plans" element={<AdminPlans />} />
              <Route path="reports" element={<AdminReports />} />
              <Route path="support" element={<AdminSupport />} />
              <Route path="settings" element={<AdminSettings />} />
            </Route>

            <Route path="/index" element={<Navigate to="/" replace />} />
            <Route path="*" element={<NotFound />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </TooltipProvider>
  </QueryClientProvider>
);

export default App;
