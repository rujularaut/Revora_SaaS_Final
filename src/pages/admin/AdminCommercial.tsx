import { useSearchParams } from "react-router-dom";
import { PageHeader } from "@/components/dashboard/StatCard";
import { AdminCoupons } from "@/pages/admin/AdminCoupons";
import { AdminPlans } from "@/pages/admin/AdminPages";

type CommercialView = "plans" | "coupons";

export default function AdminCommercial() {
  const [searchParams, setSearchParams] = useSearchParams();
  const view: CommercialView = searchParams.get("view") === "coupons" ? "coupons" : "plans";

  return (
    <>
      <PageHeader
        title="Plans & coupons"
        subtitle="Manage the Growth and Pro plan catalog alongside checkout coupons."
      />
      <div className="mb-6 flex flex-wrap gap-2" aria-label="Plans and coupons views">
        {(["plans", "coupons"] as const).map((next) => (
          <button
            key={next}
            type="button"
            aria-pressed={view === next}
            onClick={() => setSearchParams(next === "plans" ? {} : { view: next })}
            className={`rounded-full px-4 py-2 text-sm font-medium capitalize ${
              view === next ? "bg-primary text-primary-foreground" : "border border-border hover:bg-muted"
            }`}
          >
            {next === "plans" ? "Plans" : "Offers & coupons"}
          </button>
        ))}
      </div>
      {view === "plans" ? <AdminPlans compact /> : <AdminCoupons compact />}
    </>
  );
}
