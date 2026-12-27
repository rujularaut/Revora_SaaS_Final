import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { HashRouter, Route, Routes, Navigate } from "react-router-dom";
import { Toaster as Sonner } from "@/components/ui/sonner";
import { Toaster } from "@/components/ui/toaster";
import { TooltipProvider } from "@/components/ui/tooltip";
import { AuthProvider } from "@/lib/auth";
import { ProtectedRoute } from "@/components/auth/ProtectedRoute";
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
import ResetPassword from "@/pages/auth/ResetPassword";
import AdminLogin from "@/pages/auth/AdminLogin";
import AdminAuditLog from "@/pages/admin/AdminAuditLog";

import UserLayout from "@/pages/user/UserLayout";
import Overview from "@/pages/user/Overview";
import Reviews from "@/pages/user/Reviews";
import AIReplies from "@/pages/user/AIReplies";
import Alerts from "@/pages/user/Alerts";
import GoogleProfile from "@/pages/user/GoogleProfile";
import WhatsAppSettings from "@/pages/user/WhatsAppSettings";
import Analytics from "@/pages/user/Analytics";
import Billing from "@/pages/user/Billing";
import Offers from "@/pages/user/Offers";
import Settings from "@/pages/user/Settings";
import Support from "@/pages/user/Support";

import AdminLayout from "@/pages/admin/AdminLayout";
import AdminOverview from "@/pages/admin/AdminOverview";
import AdminUsers from "@/pages/admin/AdminUsers";
import AdminCommercial from "@/pages/admin/AdminCommercial";
import AdminPayments from "@/pages/admin/AdminPayments";
import {
  AdminReviewsMonitor, AdminAIUsage, AdminWhatsAppLogs, AdminGoogleHealth, AdminReports, AdminSupport, AdminSettings,
} from "@/pages/admin/AdminPages";

const queryClient = new QueryClient();

const App = () => (
  <QueryClientProvider client={queryClient}>
    <TooltipProvider>
      <Toaster />
      <Sonner />
      <AuthProvider>
        <HashRouter>
          <Routes>
            <Route element={<MarketingLayout />}>
              <Route path="/" element={<Home />} />
              <Route path="/how-it-works" element={<HowItWorks />} />
              <Route path="/features" element={<Features />} />
              <Route path="/who-its-for" element={<WhoItsFor />} />
              <Route path="/about" element={<About />} />
              <Route path="/contact" element={<Contact />} />
            </Route>

            {/* Public-only routes (redirect to /app or /admin if logged in) */}
            <Route
              path="/login"
              element={
                <ProtectedRoute publicOnly>
                  <Login />
                </ProtectedRoute>
              }
            />
            <Route
              path="/signup"
              element={
                <ProtectedRoute publicOnly>
                  <Signup />
                </ProtectedRoute>
              }
            />
            <Route
              path="/forgot-password"
              element={
                <ProtectedRoute publicOnly>
                  <ForgotPassword />
                </ProtectedRoute>
              }
            />
            <Route
              path="/reset-password"
              element={
                <ProtectedRoute publicOnly>
                  <ResetPassword />
                </ProtectedRoute>
              }
            />
            <Route
              path="/admin/login"
              element={
                <ProtectedRoute publicOnly>
                  <AdminLogin />
                </ProtectedRoute>
              }
            />

            {/* Protected User Dashboard Routes */}
            <Route
              path="/app"
              element={
                <ProtectedRoute allowedRoles={["user", "admin"]}>
                  <UserLayout />
                </ProtectedRoute>
              }
            >
              <Route index element={<Overview />} />
              <Route path="reviews" element={<Reviews />} />
              <Route path="locations" element={<Navigate to="/app/google" replace />} />
              <Route path="ai-replies" element={<AIReplies />} />
              <Route path="alerts" element={<Alerts />} />
              <Route path="google" element={<GoogleProfile />} />
              <Route path="whatsapp" element={<WhatsAppSettings />} />
              <Route path="analytics" element={<Analytics />} />
              <Route path="billing" element={<Billing />} />
              <Route path="offers" element={<Offers />} />
              <Route path="settings" element={<Settings />} />
              <Route path="support" element={<Support />} />
            </Route>

            {/* Protected Admin Routes */}
            <Route
              path="/admin"
              element={
                <ProtectedRoute allowedRoles={["admin"]}>
                  <AdminLayout />
                </ProtectedRoute>
              }
            >
              <Route index element={<AdminOverview />} />
              <Route path="customers" element={<AdminUsers />} />
              <Route path="users" element={<Navigate to="/admin/customers?view=users" replace />} />
              <Route path="businesses" element={<Navigate to="/admin/customers?view=businesses" replace />} />
              <Route path="locations" element={<Navigate to="/admin/customers?view=locations" replace />} />
              <Route path="reviews" element={<AdminReviewsMonitor />} />
              <Route path="payments" element={<AdminPayments />} />
              <Route path="commercial" element={<AdminCommercial />} />
              <Route path="subscriptions" element={<Navigate to="/admin/commercial" replace />} />
              <Route path="coupons" element={<Navigate to="/admin/commercial?view=coupons" replace />} />
              <Route path="ai-usage" element={<AdminAIUsage />} />
              <Route path="whatsapp-logs" element={<AdminWhatsAppLogs />} />
              <Route path="google-health" element={<AdminGoogleHealth />} />
              <Route path="plans" element={<Navigate to="/admin/commercial?view=plans" replace />} />
              <Route path="reports" element={<AdminReports />} />
              <Route path="support" element={<AdminSupport />} />
              <Route path="audit-log" element={<AdminAuditLog />} />
              <Route path="settings" element={<AdminSettings />} />
            </Route>

            <Route path="/index" element={<Navigate to="/" replace />} />
            <Route path="*" element={<NotFound />} />
          </Routes>
        </HashRouter>
      </AuthProvider>
    </TooltipProvider>
  </QueryClientProvider>
);

export default App;
