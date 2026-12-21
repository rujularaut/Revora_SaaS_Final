import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { captureGoogleOAuthReturn, takeGoogleOAuthResult } from "@/lib/googleOAuth";
import GoogleProfile from "@/pages/user/GoogleProfile";

const status = (overrides = {}) => ({
  configured: true,
  status: "not_connected",
  verified: false,
  testing_mode: false,
  links: [],
  ...overrides,
});

const mockApi = (handler: (url: string, init: RequestInit) => [number, unknown]) => {
  const fetchMock = vi.fn(async (url: string, init: RequestInit) => {
    const [code, body] = handler(url, init);
    return new Response(JSON.stringify(body), { status: code });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
};

beforeEach(() => {
  sessionStorage.clear();
  window.history.replaceState(null, "", "/");
});

describe("OAuth return", () => {
  it("removes the code from the URL and hands it over exactly once", () => {
    window.history.replaceState(null, "", "/?code=abc&state=xyz&scope=s");
    captureGoogleOAuthReturn();
    expect(window.location.href).not.toContain("abc");
    expect(window.location.hash).toBe("#/app/google");
    expect(takeGoogleOAuthResult()).toEqual({ code: "abc", state: "xyz" });
    expect(takeGoogleOAuthResult()).toBeNull();
  });

  it("ignores unrelated query strings", () => {
    window.history.replaceState(null, "", "/?code=abc");
    captureGoogleOAuthReturn();
    expect(window.location.search).toBe("?code=abc");
    expect(takeGoogleOAuthResult()).toBeNull();
  });
});

describe("GoogleProfile", () => {
  it("does not claim a connection that does not exist", async () => {
    mockApi(() => [200, status()]);
    render(<GoogleProfile />);
    expect(await screen.findByText("Connect Google")).toBeEnabled();
    expect(screen.queryByText("Connected")).toBeNull();
    expect(screen.queryByText("Disconnect")).toBeNull();
  });

  it("disables connecting when the server is not configured", async () => {
    mockApi(() => [200, status({ configured: false })]);
    render(<GoogleProfile />);
    expect(await screen.findByText("Connect Google")).toBeDisabled();
  });

  it("asks the user to reconnect after expiry or revocation", async () => {
    mockApi(() => [200, status({ status: "needs_reconnect" })]);
    render(<GoogleProfile />);
    expect(await screen.findByText("Reconnect needed")).toBeInTheDocument();
    expect(screen.getByText("Reconnect")).toBeEnabled();
    expect(screen.queryByText("Link your Google locations")).toBeNull();
  });

  it("completes a returned authorization with the user's session", async () => {
    window.history.replaceState(null, "", "/?code=abc&state=xyz");
    captureGoogleOAuthReturn();
    const fetchMock = mockApi(() => [200, status({ status: "connected", verified: true, google_email: "o@x.test" })]);
    render(<GoogleProfile />);
    expect(await screen.findByText(/o@x\.test/)).toBeInTheDocument();
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toContain("/google/oauth/complete");
    expect(JSON.parse(init.body as string)).toEqual({ code: "abc", state: "xyz" });
    expect(init.credentials).toBe("include");
  });

  it("does not report success when completion fails", async () => {
    sessionStorage.setItem("tickreply_google_oauth", JSON.stringify({ code: "a", state: "b" }));
    mockApi((url) =>
      url.includes("complete") ? [400, { detail: "expired", code: "GOOGLE_AUTHORIZATION_EXPIRED" }] : [200, status()],
    );
    render(<GoogleProfile />);
    expect(await screen.findByText("Connect Google")).toBeInTheDocument();
    expect(screen.queryByText("Connected")).toBeNull();
  });

  const link = { location_id: 7, location_name: "Main", google_location: "locations/1", google_title: "Shop" };
  const synced = "2026-01-02T03:04:05Z";

  it("does not offer synchronization while the server refuses it", async () => {
    const fetchMock = mockApi(() => [200, status({ status: "connected", verified: true, review_sync_available: false, links: [link] })]);
    render(<GoogleProfile />);
    const button = await screen.findByRole("button", { name: "Sync not available" });
    expect(button).toBeDisabled();
    fireEvent.click(button);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(screen.getByText(/Copying reviews from Google is not available yet/)).toBeInTheDocument();
    expect(screen.getByText("Reviews were never synchronized")).toBeInTheDocument();
  });

  it.each([
    ["succeeded", synced, /^Reviews last synchronized on/],
    ["failed", synced, /^The last review synchronization failed\. It last worked on/],
    ["failed", null, /failed, and none has worked yet/],
    ["running", null, /are being synchronized now/],
  ])("describes a synchronization that %s", async (state, last, expected) => {
    mockApi(() => [200, status({
      status: "connected", verified: true, review_sync_available: true,
      links: [{ ...link, reviews_sync_state: state, reviews_synced_at: last }],
    })]);
    render(<GoogleProfile />);
    expect(await screen.findByText(expected)).toBeInTheDocument();
  });

  it("does not synchronize over a dead connection", async () => {
    mockApi(() => [200, status({ status: "needs_reconnect", review_sync_available: true, links: [link] })]);
    render(<GoogleProfile />);
    expect(await screen.findByRole("button", { name: "Sync reviews" })).toBeDisabled();
    expect(screen.queryByText("Linked")).toBeNull();
  });

  it("shows no success if a synchronization fails", async () => {
    const fetchMock = mockApi((url) => url.includes("/sync-reviews")
      ? [503, { detail: "Not available", code: "GOOGLE_SYNC_DISABLED" }]
      : [200, status({ status: "connected", verified: true, review_sync_available: true, links: [link] })]);
    render(<GoogleProfile />);
    fireEvent.click(await screen.findByRole("button", { name: "Sync reviews" }));
    await waitFor(() => expect(fetchMock.mock.calls.filter(([url]) => url.includes("/google/status"))).toHaveLength(2));
    expect(screen.getByText("Reviews were never synchronized")).toBeInTheDocument();
  });

  const profiles = [{ name: "locations/1", title: "Shop", address: "", city: "" }];
  const linking = (own: { id: number; name: string }[], limit: number, links: unknown[] = []) =>
    mockApi((url) => {
      if (url.includes("/google/status")) return [200, status({ status: "connected", verified: true, links })];
      if (url.includes("/google/accounts")) return [200, [{ name: "accounts/1", display_name: "Biz" }]];
      if (url.includes("/google/locations")) return [200, profiles];
      if (url.includes("/billing/subscription")) return [200, { locations_limit: limit }];
      return [200, own];
    });

  it("links to the existing location when the plan has no room for another", async () => {
    const fetchMock = linking([{ id: 7, name: "Main Outlet" }], 1);
    render(<GoogleProfile />);
    fireEvent.click(await screen.findByText("Load from Google"));
    expect(await screen.findByLabelText("TickReply location for Shop")).toHaveValue("7");
    expect(screen.queryByText("Add as new location")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Link" }));
    await waitFor(() => expect(fetchMock.mock.calls.some(([url]) => url.endsWith("/google/links"))).toBe(true));
    const [, init] = fetchMock.mock.calls.find(([url]) => url.endsWith("/google/links"))!;
    expect(JSON.parse(init.body as string).location_id).toBe(7);
  });

  it("says so when every location of the plan is linked", async () => {
    linking([{ id: 7, name: "Main Outlet" }], 1, [{ location_id: 7, location_name: "Main Outlet", google_location: "locations/2", google_title: "Other" }]);
    render(<GoogleProfile />);
    fireEvent.click(await screen.findByText("Load from Google"));
    expect(await screen.findByText(/Your plan covers 1 location, all in use/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Link" })).toBeNull();
  });

  it("offers a new location when there is room", async () => {
    linking([{ id: 7, name: "Main Outlet" }], 5);
    render(<GoogleProfile />);
    fireEvent.click(await screen.findByText("Load from Google"));
    expect(await screen.findByLabelText("TickReply location for Shop")).toHaveValue("new");
  });
});
