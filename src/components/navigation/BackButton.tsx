import { ArrowLeft } from "lucide-react";
import { useNavigate } from "react-router-dom";

export function BackButton({ fallback = "/" }: { fallback?: string }) {
  const navigate = useNavigate();
  const canGoBack = typeof window.history.state?.idx === "number" && window.history.state.idx > 0;

  return (
    <button
      type="button"
      onClick={() => (canGoBack ? navigate(-1) : navigate(fallback))}
      aria-label={canGoBack ? "Go back to the previous page" : "Go back"}
      className="inline-flex items-center gap-2 rounded-full border border-border bg-background px-4 py-2 text-sm font-medium text-foreground/80 transition hover:bg-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
    >
      <ArrowLeft className="size-4" aria-hidden="true" />
      Back
    </button>
  );
}
