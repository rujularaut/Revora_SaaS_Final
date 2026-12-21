import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle } from "lucide-react";
import { apiClient } from "@/lib/api";
import { formatDay, PLAN_CHANGED_EVENT, type Subscription } from "@/lib/billing";

/** Says above every page that the trial or plan has ended or is paused. The server enforces it either way. */
export function PlanNotice() {
  const [subscription, setSubscription] = useState<Subscription | null>(null);

  useEffect(() => {
    let active = true;
    const load = () =>
      apiClient<Subscription>("/billing/subscription")
        .then((s) => active && setSubscription(s))
        .catch(() => {}); // Refused actions explain themselves, so a failure here stays quiet.
    load();
    const events = [PLAN_CHANGED_EVENT, "focus"];
    events.forEach((name) => window.addEventListener(name, load));
    return () => {
      active = false;
      events.forEach((name) => window.removeEventListener(name, load));
    };
  }, []);

  if (!subscription || subscription.has_access) return null;
  return (
    <div role="status" className="mb-6 rounded-lg bg-warning/15 p-4 text-sm flex gap-2">
      <AlertTriangle className="size-4 shrink-0 mt-0.5" />
      {subscription.on_hold ? (
        <span>
          The payment for your current plan is disputed, so your plan and its remaining time are paused until that is decided. You can still see and
          delete your data. <Link to="/app/billing" className="underline font-medium">See your payments</Link>
        </span>
      ) : (
      <span>
        Your {subscription.kind === "trial" ? "trial" : "plan"} ended on {formatDay(subscription.ends_at)}. You can still see and
        delete your data, but not add reviews, approve replies or synchronize.{" "}
        <Link to="/app/billing" className="underline font-medium">Choose a plan</Link>
      </span>
      )}
    </div>
  );
}
