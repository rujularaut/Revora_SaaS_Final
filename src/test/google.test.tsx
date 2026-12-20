import { render, screen } from "@testing-library/react";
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
    sessionStorage.setItem("revora_token", "session-token");
    window.history.replaceState(null, "", "/?code=abc&state=xyz");
    captureGoogleOAuthReturn();
    const fetchMock = mockApi(() => [200, status({ status: "connected", verified: true, google_email: "o@x.test" })]);
    render(<GoogleProfile />);
    expect(await screen.findByText(/o@x\.test/)).toBeInTheDocument();
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toContain("/google/oauth/complete");
    expect(JSON.parse(init.body as string)).toEqual({ code: "abc", state: "xyz" });
    expect((init.headers as Record<string, string>).Authorization).toBe("Bearer session-token");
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
});
