/** The server sends null for a metric it cannot calculate. That is never the same as 0. */
export type Metric = number | null | undefined;

export const formatMetric = (value: Metric, digits = 0): string => (value == null ? "—" : value.toFixed(digits));

export const formatRupees = (value: Metric): string =>
  value == null ? "—" : `₹${value.toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;

export const UNAVAILABLE = "Not available";

export const TOTALS_UNAVAILABLE =
  "Review totals, ratings and trends are not available for locations linked to Google. Your reviews are still listed in the inbox.";
