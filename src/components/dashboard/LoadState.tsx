import { ReactNode } from "react";
import { AlertTriangle, Loader2 } from "lucide-react";

export function LoadError({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div role="alert" className="card-soft p-8 text-center">
      <AlertTriangle className="size-8 text-destructive mx-auto mb-2" />
      <h3 className="font-semibold">Could not load</h3>
      <p className="text-sm mt-1 text-muted-foreground">{message}</p>
      <button onClick={onRetry} className="mt-4 rounded-full border border-border px-4 py-2 text-xs font-medium hover:bg-secondary transition">
        Try again
      </button>
    </div>
  );
}

interface LoadStateProps<T> {
  load: { data: T | null; error: string | null; reload: () => void };
  loading: string;
  children: (data: T) => ReactNode;
}

/** Shows `children` only with data that was really loaded. */
export function LoadState<T>({ load, loading, children }: LoadStateProps<T>) {
  if (load.data === null) {
    return load.error ? (
      <LoadError message={load.error} onRetry={load.reload} />
    ) : (
      <div className="flex items-center justify-center p-12 text-muted-foreground">
        <Loader2 className="size-6 animate-spin mr-2" /> {loading}
      </div>
    );
  }
  return (
    <>
      {load.error && (
        <p role="alert" className="mb-4 text-xs text-destructive">
          Could not refresh, so this may be out of date. {load.error}
        </p>
      )}
      {children(load.data)}
    </>
  );
}
