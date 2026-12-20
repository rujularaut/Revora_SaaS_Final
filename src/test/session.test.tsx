import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { PhoneVerification, isSamePhone } from "@/components/PhoneVerification";
import { apiClient } from "@/lib/api";
import { AuthProvider, useAuth } from "@/lib/auth";

const respond = (status: number, body: unknown) =>
  vi.fn().mockImplementation(async () => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));

const State = () => {
  const { token, refreshUser, replaceToken } = useAuth();
  return (
    <>
      <p>token:{token ?? "none"}</p>
      <button onClick={() => refreshUser()}>refresh</button>
      <button onClick={() => replaceToken("new")}>replace</button>
    </>
  );
};

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
  localStorage.setItem("revora_token", "old");
  localStorage.setItem("revora_user", JSON.stringify({ id: 1, email: "a@example.com", role: "user" }));
});
afterEach(() => vi.unstubAllGlobals());

describe("session", () => {
  it("signs out when the server rejects the session", async () => {
    vi.stubGlobal("fetch", respond(401, { detail: "Your session has ended." }));
    render(<AuthProvider><State /></AuthProvider>);
    await act(async () => { await apiClient("/locations").catch(() => undefined); });
    await screen.findByText("token:none");
    expect(localStorage.getItem("revora_token")).toBeNull();
  });

  it("stays signed in when the network fails", async () => {
    const fetchMock = vi.fn().mockRejectedValue(new TypeError("offline"));
    vi.stubGlobal("fetch", fetchMock);
    render(<AuthProvider><State /></AuthProvider>);
    await act(async () => { fireEvent.click(screen.getByText("refresh")); });
    expect(fetchMock).toHaveBeenCalled();
    expect(screen.getByText("token:old")).toBeInTheDocument();
  });

  it("keeps a newer session when an old request is rejected late", async () => {
    vi.stubGlobal("fetch", respond(200, { id: 1, email: "a@example.com", role: "user" }));
    render(<AuthProvider><State /></AuthProvider>);
    let answer!: (r: Response) => void;
    // Only the old token's request is answered late; the new token works normally.
    const ok = respond(200, { id: 1, email: "a@example.com", role: "user" });
    vi.stubGlobal("fetch", vi.fn((_url: string, init: RequestInit) =>
      new Headers(init.headers).get("Authorization") === "Bearer old"
        ? new Promise<Response>((r) => { answer = r; })
        : ok()));
    const late = apiClient("/locations").catch(() => undefined);
    fireEvent.click(screen.getByText("replace"));
    await act(async () => { answer(new Response("{}", { status: 401 })); await late; });
    expect(screen.getByText("token:new")).toBeInTheDocument();
    expect(localStorage.getItem("revora_token")).toBe("new");
  });
});

describe("PhoneVerification", () => {
  it("only reports a number as verified after the server confirms the code", async () => {
    const onVerified = vi.fn();
    vi.stubGlobal("fetch", respond(200, { message: "Code requested." }));
    render(<PhoneVerification phone="+14155550100" onVerified={onVerified} />);
    fireEvent.click(screen.getByText("Send code"));
    const input = await screen.findByLabelText("Verification code");
    fireEvent.change(input, { target: { value: "123456" } });

    vi.stubGlobal("fetch", respond(400, { detail: "Wrong code" }));
    await act(async () => { fireEvent.click(screen.getByText("Verify")); });
    expect(onVerified).not.toHaveBeenCalled();

    vi.stubGlobal("fetch", respond(200, { phone_verification_token: "proof" }));
    await act(async () => { fireEvent.click(screen.getByText("Verify")); });
    await waitFor(() => expect(onVerified).toHaveBeenCalledWith("proof"));
  });

  it("compares numbers by digits", () => {
    expect(isSamePhone("+91 98765-43210", "+919876543210")).toBe(true);
    expect(isSamePhone("+91 98765-43210", "+919876543211")).toBe(false);
  });
});
