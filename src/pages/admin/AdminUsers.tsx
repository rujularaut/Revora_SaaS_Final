import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { PageHeader } from "@/components/dashboard/StatCard";
import { StatusBadge, autoTone } from "@/components/dashboard/StatusBadge";
import { LoadState } from "@/components/dashboard/LoadState";
import { Loader2, Power } from "lucide-react";
import { toast } from "sonner";
import { apiClient } from "@/lib/api";
import { displayPlanName } from "@/lib/billing";
import { messageOf, useLoad } from "@/hooks/use-load";
import { AdminTable } from "@/pages/admin/AdminTable";
import { PAYMENT_TONES } from "@/lib/admin";

interface AdminUser {
  id: string;
  name: string;
  email: string;
  business_name?: string | null;
  locations_count: number;
  plan: string | null;
  payment_status: string | null;
  connected: boolean;
  country: string;
  status: string;
}

interface BusinessRow {
  id: number;
  name: string;
  user: string;
  category: string | null;
  city: string | null;
  locations_count: number;
  rating: number | null;
  total_reviews: number | null;
  pending_replies: number | null;
  negative_reviews: number | null;
}

interface LocationRow {
  id: number;
  business_name: string;
  location_name: string;
  city: string;
  total_reviews: number | null;
  replies_posted: number | null;
  pending_replies: number | null;
  negative_reviews: number | null;
  auto_replies: number | null;
  status: string;
}

type DirectoryView = "users" | "businesses" | "locations";

const uniqueOptions = (values: Array<string | null | undefined>) =>
  [...new Set(values.filter((value): value is string => Boolean(value)))].sort((a, b) => a.localeCompare(b));

const formatCount = (value: number | null) => value === null ? "—" : value.toLocaleString();
const includes = (query: string, ...values: Array<string | null | undefined>) =>
  !query || values.some((value) => value?.toLocaleLowerCase().includes(query));

export default function AdminUsers() {
  const [searchParams, setSearchParams] = useSearchParams();
  const rawView = searchParams.get("view");
  const view: DirectoryView = rawView === "businesses" || rawView === "locations" ? rawView : "users";
  const [search, setSearch] = useState("");
  const [primaryFilter, setPrimaryFilter] = useState("");
  const [secondaryFilter, setSecondaryFilter] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);

  const users = useLoad<AdminUser[]>("/admin/users");
  const businesses = useLoad<BusinessRow[]>("/admin/businesses");
  const locations = useLoad<LocationRow[]>("/admin/locations");

  const changeView = (next: DirectoryView) => {
    setSearchParams(next === "users" ? {} : { view: next });
    setSearch("");
    setPrimaryFilter("");
    setSecondaryFilter("");
  };

  const resetFilters = () => {
    setSearch("");
    setPrimaryFilter("");
    setSecondaryFilter("");
  };

  async function setActive(userId: string, active: boolean) {
    setBusyId(userId);
    try {
      await apiClient(`/admin/users/${userId}/status?active=${active}`, { method: "PUT" });
      await users.reload();
    } catch (err) {
      toast.error(messageOf(err));
    } finally {
      setBusyId(null);
    }
  }

  const options = view === "users"
    ? [uniqueOptions(users.data?.map((row) => row.status) ?? []), uniqueOptions(users.data?.map((row) => row.country) ?? [])]
    : view === "businesses"
      ? [uniqueOptions(businesses.data?.map((row) => row.category) ?? []), uniqueOptions(businesses.data?.map((row) => row.city) ?? [])]
      : [uniqueOptions(locations.data?.map((row) => row.status) ?? []), uniqueOptions(locations.data?.map((row) => row.city) ?? [])];
  const filterLabels = view === "users"
    ? ["Status", "Country"]
    : view === "businesses"
      ? ["Category", "City"]
      : ["Status", "City"];
  const hasFilters = Boolean(search || primaryFilter || secondaryFilter);

  return (
    <>
      <PageHeader
        title="Customers & locations"
        subtitle="Manage users, their businesses, and their locations from one searchable directory."
      />
      <div className="card-soft p-4 mb-4 space-y-4">
        <div className="flex flex-wrap gap-2" aria-label="Directory views">
          {(["users", "businesses", "locations"] as const).map((next) => (
            <button
              key={next}
              type="button"
              aria-pressed={view === next}
              onClick={() => changeView(next)}
              className={`rounded-full px-4 py-2 text-sm font-medium capitalize ${
                view === next ? "bg-primary text-primary-foreground" : "border border-border hover:bg-muted"
              }`}
            >
              {next}
            </button>
          ))}
        </div>
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-[minmax(14rem,1fr)_repeat(2,minmax(9rem,12rem))_auto]">
          <input
            type="search"
            aria-label={`Search ${view}`}
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder={`Search ${view}...`}
            className="min-w-0 rounded-full border border-input bg-background px-4 py-2 text-sm"
          />
          {filterLabels.map((label, index) => (
            <select
              key={label}
              aria-label={`${label} filter`}
              value={index === 0 ? primaryFilter : secondaryFilter}
              onChange={(event) => index === 0 ? setPrimaryFilter(event.target.value) : setSecondaryFilter(event.target.value)}
              className="min-w-0 rounded-full border border-input bg-background px-3 py-2 text-sm"
            >
              <option value="">{label === "City" ? "All cities" : `All ${label.toLowerCase()}s`}</option>
              {options[index].map((option) => <option key={option} value={option}>{option}</option>)}
            </select>
          ))}
          {hasFilters && (
            <button
              type="button"
              onClick={resetFilters}
              className="rounded-full border border-border px-4 py-2 text-sm font-medium hover:bg-muted"
            >
              Clear filters
            </button>
          )}
        </div>
      </div>

      {view === "users" && (
        <LoadState load={users} loading="Loading platform users...">
          {(rows) => {
            const query = search.trim().toLocaleLowerCase();
            const filtered = rows.filter((row) =>
              includes(query, row.name, row.email, row.business_name) &&
              (!primaryFilter || row.status === primaryFilter) &&
              (!secondaryFilter || row.country === secondaryFilter));
            return (
              <AdminTable
                rows={filtered}
                rowKey={(row) => row.id}
                empty={hasFilters ? "No users match these filters." : "No users registered yet."}
                columns={[
                  { head: "Name", cell: (row) => <><div className="font-medium">{row.name}</div><div className="text-xs text-muted-foreground">{row.email}</div></> },
                  { head: "Business", cell: (row) => row.business_name || "—", className: "text-muted-foreground" },
                  { head: "Country", cell: (row) => row.country, className: "text-muted-foreground" },
                  { head: "Plan", cell: (row) => row.plan ? <StatusBadge tone="bloom">{row.payment_status === "Trial" ? "Free trial" : displayPlanName(row.plan)}</StatusBadge> : "—" },
                  { head: "Payment", cell: (row) => row.payment_status ? <StatusBadge tone={PAYMENT_TONES[row.payment_status]}>{row.payment_status}</StatusBadge> : "—" },
                  { head: "Google", cell: (row) => row.connected ? "Connected" : "—" },
                  { head: "Locations", cell: (row) => row.locations_count },
                  { head: "Status", cell: (row) => <StatusBadge tone={autoTone(row.status)}>{row.status}</StatusBadge> },
                  {
                    head: "Action",
                    cell: (row) => (
                      <button
                        type="button"
                        onClick={() => setActive(row.id, row.status !== "Active")}
                        disabled={busyId !== null}
                        className="px-2.5 py-1 text-xs rounded border border-border hover:bg-secondary flex items-center gap-1.5 transition-colors disabled:opacity-50"
                      >
                        {busyId === row.id ? <Loader2 className="size-3 animate-spin" /> : <Power className="size-3" />}
                        {row.status === "Active" ? "Suspend" : "Activate"}
                      </button>
                    ),
                  },
                ]}
              />
            );
          }}
        </LoadState>
      )}
      {view === "businesses" && (
        <LoadState load={businesses} loading="Loading businesses...">
          {(rows) => {
            const query = search.trim().toLocaleLowerCase();
            const filtered = rows.filter((row) =>
              includes(query, row.name, row.user, row.category, row.city) &&
              (!primaryFilter || row.category === primaryFilter) &&
              (!secondaryFilter || row.city === secondaryFilter));
            return (
              <AdminTable
                rows={filtered}
                rowKey={(row) => row.id}
                empty={hasFilters ? "No businesses match these filters." : "No businesses registered yet."}
                columns={[
                  { head: "Business", cell: (row) => row.name, className: "font-medium" },
                  { head: "User", cell: (row) => row.user, className: "text-muted-foreground" },
                  { head: "Category", cell: (row) => row.category ? <StatusBadge tone="bloom">{row.category}</StatusBadge> : "—" },
                  { head: "City", cell: (row) => row.city || "—" },
                  { head: "Locations", cell: (row) => row.locations_count },
                  { head: "Rating", cell: (row) => row.rating == null ? "—" : row.rating.toFixed(1) },
                  { head: "Reviews", cell: (row) => formatCount(row.total_reviews) },
                  { head: "Pending", cell: (row) => formatCount(row.pending_replies) },
                  { head: "Negative", cell: (row) => formatCount(row.negative_reviews), className: "text-destructive" },
                ]}
              />
            );
          }}
        </LoadState>
      )}
      {view === "locations" && (
        <LoadState load={locations} loading="Loading locations...">
          {(rows) => {
            const query = search.trim().toLocaleLowerCase();
            const filtered = rows.filter((row) =>
              includes(query, row.business_name, row.location_name, row.city, row.status) &&
              (!primaryFilter || row.status === primaryFilter) &&
              (!secondaryFilter || row.city === secondaryFilter));
            return (
              <AdminTable
                rows={filtered}
                rowKey={(row) => row.id}
                empty={hasFilters ? "No locations match these filters." : "No locations found."}
                columns={[
                  { head: "Business", cell: (row) => row.business_name, className: "font-medium" },
                  { head: "Location", cell: (row) => row.location_name },
                  { head: "City", cell: (row) => row.city },
                  { head: "Reviews", cell: (row) => formatCount(row.total_reviews) },
                  { head: "Replies posted", cell: (row) => formatCount(row.replies_posted) },
                  { head: "Pending", cell: (row) => formatCount(row.pending_replies) },
                  { head: "Negative", cell: (row) => formatCount(row.negative_reviews) },
                  { head: "Auto-replies", cell: (row) => formatCount(row.auto_replies) },
                  { head: "Status", cell: (row) => <StatusBadge tone={row.status === "Connected" ? "connected" : row.status === "Sync Failed" ? "syncfailed" : "reconnect"}>{row.status}</StatusBadge> },
                ]}
              />
            );
          }}
        </LoadState>
      )}
    </>
  );
}
