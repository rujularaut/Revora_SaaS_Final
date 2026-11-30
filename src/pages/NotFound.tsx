import { useLocation, useNavigate } from "react-router-dom";
import { useEffect } from "react";
import { ArrowLeft } from "lucide-react";
import usePageMeta from "@/hooks/usePageMeta";

const NotFound = () => {
  usePageMeta("Page not found | TickReply", "Oops! Page not found.", true);

  const location = useLocation();
  const navigate = useNavigate();

  useEffect(() => {
    console.error("404 Error: User attempted to access non-existent route:", location.pathname);
  }, [location.pathname]);

  // A 404 is normally reached by following a stale or mistyped link, so the most
  // useful way out is the screen the visitor came from. When the tab was opened
  // directly on the bad URL there is no previous entry to return to, so fall
  // back to Home instead of leaving the button inert.
  const canGoBack = window.history.length > 1;
  const handleBack = () => {
    if (canGoBack) {
      navigate(-1);
    } else {
      navigate("/");
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-muted px-6">
      <div className="text-center">
        <h1 className="mb-4 text-4xl font-bold">404</h1>
        <p className="mb-6 text-xl text-muted-foreground">Oops! Page not found</p>
        <div className="flex flex-col sm:flex-row items-center justify-center gap-3">
          <button
            type="button"
            onClick={handleBack}
            aria-label={canGoBack ? "Back to previous page" : "Go to home page"}
            title={canGoBack ? "Back to previous page" : "Go to home page"}
            className="inline-flex items-center gap-2 rounded-full bg-primary text-primary-foreground px-5 py-2.5 text-xs font-semibold shadow-sm transition hover:opacity-90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background"
          >
            <ArrowLeft className="size-4" aria-hidden="true" />
            Back
          </button>
          <a href="/" className="text-primary underline hover:text-primary/90 text-xs font-medium">
            Return to Home
          </a>
        </div>
      </div>
    </div>
  );
};

export default NotFound;
