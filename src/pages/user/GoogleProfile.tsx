import { useCallback, useEffect, useRef, useState } from "react";
import { PageHeader } from "@/components/dashboard/StatCard";
import { ConfirmActionDialog } from "@/components/dashboard/ConfirmActionDialog";
import BusinessLocations from "@/components/locations/BusinessLocations";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { apiClient } from "@/lib/api";
import type { GoogleAccount, GoogleLink, GoogleLocation, GoogleStatus, LocationSummary } from "@/lib/contracts";
import type { Subscription } from "@/lib/billing";
import { takeGoogleOAuthResult } from "@/lib/googleOAuth";
import { toast } from "sonner";
import { AlertTriangle, Link2, Loader2, Plug, RefreshCw, ShieldCheck, Unlink, X } from "lucide-react";

const STATUS_VIEW = {
  connected: { title: "Connected", badge: "Connected", tone: "connected" },
  needs_reconnect: { title: "Reconnect needed", badge: "Needs reconnect", tone: "reconnect" },
  not_connected: { title: "Not connected", badge: "Not connected", tone: "neutral" },
} as const;

const CREATE_NEW = "new";
const outlineButton =
  "rounded-full border border-border px-4 py-2 text-sm font-medium inline-flex items-center gap-2 disabled:opacity-50";
const primaryButton =
  "rounded-full bg-primary text-primary-foreground px-4 py-2 text-sm font-medium inline-flex items-center gap-2 disabled:opacity-50";

const messageOf = (err: unknown) => (err instanceof Error ? err.message : "Something went wrong. Please try again.");
const formatDate = (value?: string | null) => (value ? new Date(value).toLocaleString() : "—");

/** What is known about the reviews of a linked location. A failure never hides the last success. */
function syncText(link: GoogleLink) {
  const last = link.reviews_synced_at ? formatDate(link.reviews_synced_at) : null;
  if (link.reviews_sync_state === "running") return "Reviews are being synchronized now";
  if (link.reviews_sync_state === "partial") {
    return `Some new reviews were skipped because the plan allowance was reached${last ? `. Last synchronized on ${last}` : ""}`;
  }
  if (link.reviews_sync_state === "failed") {
    return `The last review synchronization failed${link.reviews_sync_error ? ` (${link.reviews_sync_error})` : ""}${last ? `. It last worked on ${last}` : ", and none has worked yet"}`;
  }
  return last ? `Reviews last synchronized on ${last}` : "Reviews were never synchronized";
}

export default function GoogleProfile() {
  const [status, setStatus] = useState<GoogleStatus | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [syncingId, setSyncingId] = useState<number | null>(null);
  const [pendingAction, setPendingAction] = useState<
    { type: "disconnect" } | { type: "unlink"; link: GoogleLink } | null
  >(null);
  const [locationsRefreshKey, setLocationsRefreshKey] = useState(0);
  const started = useRef(false);

  const loadStatus = useCallback(async () => {
    setLoadError(null);
    try {
      setStatus(await apiClient<GoogleStatus>("/google/status"));
    } catch (err) {
      setLoadError(messageOf(err));
    }
  }, []);

  const refreshGoogleStatus = useCallback(async () => {
    await loadStatus();
    setLocationsRefreshKey((key) => key + 1);
  }, [loadStatus]);

  useEffect(() => {
    if (started.current) return;
    started.current = true;

    (async () => {
      const result = takeGoogleOAuthResult();
      if (result && "error" in result) {
        toast.error(
          result.error === "access_denied"
            ? "Google access was not granted, so nothing was connected."
            : "Google could not complete the connection. Please try again.",
        );
      } else if (result) {
        try {
          setStatus(await apiClient<GoogleStatus>("/google/oauth/complete", { method: "POST", data: result }));
          toast.success("Google account connected.");
          return;
        } catch (err) {
          toast.error(messageOf(err));
        }
      }
      await refreshGoogleStatus();
    })();
  }, [refreshGoogleStatus]);

  const connect = async () => {
    setBusy(true);
    try {
      const { authorization_url } = await apiClient<{ authorization_url: string }>("/google/oauth/start", {
        method: "POST",
      });
      window.location.assign(authorization_url);
    } catch (err) {
      toast.error(messageOf(err));
      setBusy(false);
    }
  };

  const disconnect = async () => {
    setBusy(true);
    try {
      const { revoked_at_google } = await apiClient<{ revoked_at_google: boolean }>("/google/disconnect", {
        method: "POST",
      });
      if (revoked_at_google) {
        toast.success("Google account disconnected.");
      } else {
        toast.warning(
          "Disconnected from TickReply. You can also remove TickReply at myaccount.google.com/connections.",
          { duration: 10000 },
        );
      }
      await refreshGoogleStatus();
      setPendingAction(null);
    } catch (err) {
      toast.error(messageOf(err));
    } finally {
      setBusy(false);
    }
  };

  const unlink = async (locationId: number) => {
    setBusy(true);
    try {
      await apiClient(`/google/links/${locationId}`, { method: "DELETE" });
      toast.success("Google profile unlinked. Your TickReply location and reviews remain.");
      await refreshGoogleStatus();
      setPendingAction(null);
    } catch (err) {
      toast.error(messageOf(err));
    } finally {
      setBusy(false);
    }
  };

  // Only offered if the server allows it; the server checks that itself.
  const syncReviews = async (locationId: number) => {
    setBusy(true);
    setSyncingId(locationId);
    try {
      await apiClient(`/google/links/${locationId}/sync-reviews`, { method: "POST" });
      toast.success("Reviews synchronized.");
    } catch (err) {
      toast.error(messageOf(err));
    } finally {
      await refreshGoogleStatus();
      setSyncingId(null);
      setBusy(false);
    }
  };

  const header = (
    <PageHeader title="Google Business Profile" subtitle="Manage your secure connection to Google." />
  );

  if (!status) {
    return (
      <>
        {header}
        <div className="card-soft p-8 flex items-center gap-3 text-muted-foreground">
          {loadError ? (
            <>
              <span>{loadError}</span>
              <button onClick={loadStatus} className={outlineButton}>Try again</button>
            </>
          ) : (
            <><Loader2 className="size-5 animate-spin" /> Checking your Google connection...</>
          )}
        </div>
        <BusinessLocations refreshKey={locationsRefreshKey} />
      </>
    );
  }

  const view = STATUS_VIEW[status.status];
  const hasConnection = status.status !== "not_connected";

  return (
    <>
      {header}
      <div className="card-soft p-8">
        <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
          <div className="flex items-start gap-4">
            <div className="size-12 rounded-xl bg-bloom-soft text-bloom grid place-items-center">
              {status.status === "needs_reconnect" ? <AlertTriangle className="size-6" /> : <ShieldCheck className="size-6" />}
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h3 className="font-serif text-2xl">{view.title}</h3>
                <StatusBadge tone={view.tone}>{view.badge}</StatusBadge>
              </div>
              <p className="text-sm text-muted-foreground mt-1">
                {hasConnection
                  ? `Authorized via Google OAuth${status.google_email ? ` · ${status.google_email}` : ""}`
                  : "Connect the Google account that manages your business profile."}
              </p>
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              onClick={connect}
              disabled={busy || !status.configured}
              className={status.status === "connected" ? outlineButton : primaryButton}
            >
              <Plug className="size-3.5" /> {hasConnection ? "Reconnect" : "Connect Google"}
            </button>
            {hasConnection && (
              <button
                onClick={() => setPendingAction({ type: "disconnect" })}
                disabled={busy}
                className="rounded-full border border-destructive/30 text-destructive px-4 py-2 text-sm font-medium inline-flex items-center gap-2 disabled:opacity-50"
              >
                <X className="size-3.5" /> Disconnect
              </button>
            )}
          </div>
        </div>

        {!status.configured && (
          <Notice>Google connection is not available yet because this server has not been configured for it.</Notice>
        )}
        {status.status === "needs_reconnect" && (
          <Notice>Google no longer accepts this connection: it expired or access was removed. Reconnect to continue.</Notice>
        )}
        {status.status === "connected" && !status.verified && (
          <Notice>
            We could not confirm this connection with Google just now. The last known status is shown.{" "}
            <button onClick={loadStatus} className="underline">Check again</button>
          </Notice>
        )}
        {loadError && <Notice>Could not refresh, so this may be out of date. {loadError}</Notice>}
        {status.testing_mode && status.configured && (
          <Notice>
            TickReply&apos;s Google access is in testing: only approved test accounts can connect, and each
            connection must be renewed every 7 days.
          </Notice>
        )}

        {hasConnection && (
          <div className="grid sm:grid-cols-4 gap-4 mt-8 pt-8 border-t border-border">
            <Detail label="Linked locations" value={String(status.links.length)} />
            <Detail label="Connected since" value={formatDate(status.connected_at)} />
            <Detail label="Last confirmed" value={formatDate(status.last_verified_at)} />
            <Detail
              label="Reconnect by"
              value={status.refresh_token_expires_at ? formatDate(status.refresh_token_expires_at) : "No fixed date"}
            />
          </div>
        )}

        <div className="mt-8 rounded-lg bg-secondary/50 p-4 text-sm text-muted-foreground">
          <ShieldCheck className="inline size-4 mr-2 text-bloom" />
          We never see your Google password. Access is stored encrypted and you can disconnect at any time.
        </div>
      </div>

      <BusinessLocations refreshKey={locationsRefreshKey} />

      {status.links.length > 0 && (
        <div className="card-soft p-8 mt-6">
          <h3 className="font-serif text-xl">Linked locations</h3>
          <p className="text-sm text-muted-foreground mt-1 mb-4">
            {status.review_sync_available
              ? "Eligible linked locations can be synchronized. It copies reviews and publishes nothing."
              : "Copying reviews from Google is not available yet. No linked location is currently eligible for review synchronization. Check plan access and server configuration."}
          </p>
          <ul className="divide-y divide-border">
            {status.links.map((link) => {
              const running = syncingId === link.location_id || link.reviews_sync_state === "running";
              const syncAvailable = link.in_plan !== false && (link.review_sync_available ?? status.review_sync_available);
              return (
                <li key={link.location_id} className="py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-sm">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-medium">{link.location_name}</span>
                      <span className="text-muted-foreground">Google: {link.google_title}</span>
                      {status.status === "needs_reconnect" ? (
                        <StatusBadge tone="reconnect">Needs reconnect</StatusBadge>
                      ) : (
                        <StatusBadge tone="connected">Linked</StatusBadge>
                      )}
                    </div>
                    <div className={`text-xs mt-1 ${link.reviews_sync_state === "failed" ? "text-destructive" : "text-muted-foreground"}`}>
                      {syncText(link)}
                    </div>
                    {link.in_plan === false && (
                      <div className="text-xs mt-1 text-muted-foreground">This location is paused by your plan and cannot be synchronized.</div>
                    )}
                  </div>
                  <div className="flex flex-wrap gap-2 shrink-0">
                    <button
                      onClick={() => syncReviews(link.location_id)}
                      disabled={busy || running || !syncAvailable || status.status !== "connected"}
                      className={outlineButton}
                    >
                      <RefreshCw className={`size-3.5 ${running ? "animate-spin" : ""}`} />
                      {!syncAvailable ? "Sync not available" : running ? "Synchronizing..." : "Sync reviews"}
                    </button>
                    <button
                      onClick={() => setPendingAction({ type: "unlink", link })}
                      disabled={busy}
                      className={outlineButton}
                    >
                      <Unlink className="size-3.5" /> Unlink
                    </button>
                  </div>
                </li>
              );
            })}
          </ul>
        </div>
      )}

      {status.status === "connected" && <LinkLocations status={status} onChanged={refreshGoogleStatus} />}
      <ConfirmActionDialog
        open={pendingAction !== null}
        onOpenChange={(open) => !open && setPendingAction(null)}
        title={pendingAction?.type === "disconnect" ? "Disconnect Google?" : "Unlink this Google location?"}
        description={
          pendingAction?.type === "disconnect"
            ? "TickReply will remove the Google authorization and unlink all linked Google locations. Your TickReply locations and stored reviews remain. Google revocation can depend on whether this Google account is shared."
            : `This removes the Google profile association for ${pendingAction?.type === "unlink" ? pendingAction.link.location_name : "this location"}. The TickReply location and its stored reviews remain.`
        }
        confirmLabel={pendingAction?.type === "disconnect" ? "Disconnect Google" : "Unlink location"}
        pendingLabel={pendingAction?.type === "disconnect" ? "Disconnecting..." : "Unlinking..."}
        pending={busy}
        onConfirm={() =>
          pendingAction?.type === "disconnect"
            ? disconnect()
            : pendingAction?.type === "unlink"
              ? unlink(pendingAction.link.location_id)
              : undefined
        }
      />
    </>
  );
}

function LinkLocations({ status, onChanged }: { status: GoogleStatus; onChanged: () => Promise<void> }) {
  const [accounts, setAccounts] = useState<GoogleAccount[] | null>(null);
  const [account, setAccount] = useState("");
  const [googleLocations, setGoogleLocations] = useState<GoogleLocation[] | null>(null);
  const [ownLocations, setOwnLocations] = useState<LocationSummary[]>([]);
  const [locationsLimit, setLocationsLimit] = useState<number | null>(null);
  const [targets, setTargets] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);

  // Google errors can mean the connection just died, so refresh the status as well.
  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    try {
      await action();
    } catch (err) {
      toast.error(messageOf(err));
      await onChanged();
    } finally {
      setBusy(false);
    }
  };

  const selectAccount = async (name: string) => {
    setAccount(name);
    setGoogleLocations(null);
    if (!name) return;
    const [fromGoogle, own, subscription] = await Promise.all([
      apiClient<GoogleLocation[]>(`/google/locations?account=${encodeURIComponent(name)}`),
      apiClient<LocationSummary[]>("/locations"),
      // Only decides what is offered here; the server checks the limit itself.
      apiClient<Subscription>("/billing/subscription").catch(() => null),
    ]);
    setLocationsLimit(subscription?.locations_limit ?? null);
    setGoogleLocations(fromGoogle);
    setOwnLocations(own);
  };

  const loadAccounts = () =>
    run(async () => {
      const found = await apiClient<GoogleAccount[]>("/google/accounts");
      setAccounts(found);
      if (found.length === 1) await selectAccount(found[0].name);
    });

  const link = (googleLocation: string) =>
    run(async () => {
      const target = targetOf(googleLocation);
      await apiClient("/google/links", {
        method: "POST",
        data: {
          account,
          google_location: googleLocation,
          location_id: target === CREATE_NEW ? null : Number(target),
        },
      });
      toast.success("Location linked.");
      await onChanged();
      await selectAccount(account);
    });

  const linkedIds = new Set(status.links.map((l) => l.location_id));
  const linkedNames = new Set(status.links.map((l) => l.google_location));
  const available = ownLocations.filter((l) => !linkedIds.has(l.id) && l.in_plan !== false);
  // Every account starts with one location, so on a small plan the first profile belongs to it.
  const hasRoom = locationsLimit === null || ownLocations.length < locationsLimit;
  const canLink = hasRoom || available.length > 0;

  function targetOf(googleLocation: string) {
    const chosen = targets[googleLocation];
    if (chosen === CREATE_NEW ? hasRoom : available.some((l) => String(l.id) === chosen)) return chosen;
    return hasRoom ? CREATE_NEW : String(available[0]?.id ?? "");
  }

  return (
    <div className="card-soft p-8 mt-6">
      <div className="flex items-center justify-between gap-4">
        <div>
          <h3 className="font-serif text-xl">Link your Google locations</h3>
          <p className="text-sm text-muted-foreground mt-1">Choose which profiles TickReply should work with.</p>
        </div>
        <button onClick={loadAccounts} disabled={busy} className={outlineButton}>
          {busy ? <Loader2 className="size-3.5 animate-spin" /> : <RefreshCw className="size-3.5" />}
          {accounts ? "Reload" : "Load from Google"}
        </button>
      </div>

      {accounts?.length === 0 && (
        <p className="mt-6 text-sm text-muted-foreground">This Google account does not manage any business profiles.</p>
      )}
      {accounts && accounts.length > 1 && (
        <select
          aria-label="Google account"
          value={account}
          disabled={busy}
          onChange={(e) => {
            const name = e.target.value;
            run(() => selectAccount(name));
          }}
          className="mt-6 w-full max-w-sm rounded-xl border border-input bg-background px-3 py-2 text-sm"
        >
          <option value="">Choose a business account</option>
          {accounts.map((a) => (
            <option key={a.name} value={a.name}>{a.display_name}</option>
          ))}
        </select>
      )}

      {googleLocations && !canLink && (
        <p className="mt-6 text-sm text-muted-foreground">
          Your plan covers {locationsLimit} {locationsLimit === 1 ? "location" : "locations"}, all in use. Choose a larger plan under Billing to link more.
        </p>
      )}
      {googleLocations?.length === 0 && (
        <p className="mt-6 text-sm text-muted-foreground">This account has no locations.</p>
      )}
      {googleLocations && googleLocations.length > 0 && (
        <ul className="mt-6 divide-y divide-border">
          {googleLocations.map((g) => (
            <li key={g.name} className="py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-sm">
              <div>
                <div className="font-medium">{g.title}</div>
                <div className="text-muted-foreground text-xs">{[g.address, g.city].filter(Boolean).join(", ")}</div>
              </div>
              {linkedNames.has(g.name) ? (
                <StatusBadge tone="connected">Linked</StatusBadge>
              ) : canLink && (
                <div className="flex items-center gap-2">
                  <select
                    aria-label={`TickReply location for ${g.title}`}
                    value={targetOf(g.name)}
                    onChange={(e) => setTargets((prev) => ({ ...prev, [g.name]: e.target.value }))}
                    className="rounded-xl border border-input bg-background px-3 py-2 text-xs"
                  >
                    {hasRoom && <option value={CREATE_NEW}>Add as new location</option>}
                    {available.map((l) => (
                      <option key={l.id} value={String(l.id)}>{l.name}</option>
                    ))}
                  </select>
                  <button onClick={() => link(g.name)} disabled={busy} className={primaryButton}>
                    <Link2 className="size-3.5" /> Link
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Notice({ children }: { children: React.ReactNode }) {
  return (
    <div className="mt-6 rounded-lg bg-warning/15 p-4 text-sm flex gap-2">
      <AlertTriangle className="size-4 shrink-0 mt-0.5" />
      <span>{children}</span>
    </div>
  );
}

function Detail({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <div className="text-xs uppercase tracking-wider text-muted-foreground">{label}</div>
      <div className="mt-1 font-medium">{value}</div>
    </div>
  );
}
