import { Outlet, useLocation } from "react-router-dom";
import MarketingNav from "./MarketingNav";
import MarketingFooter from "./MarketingFooter";
import { BackButton } from "@/components/navigation/BackButton";

export default function MarketingLayout() {
  const { pathname } = useLocation();

  return (
    <div className="min-h-screen flex flex-col bg-background text-foreground">
      <MarketingNav />
      {pathname !== "/" && (
        <div className="container pt-5">
          <BackButton />
        </div>
      )}
      <main className="flex-1"><Outlet /></main>
      <MarketingFooter />
    </div>
  );
}
