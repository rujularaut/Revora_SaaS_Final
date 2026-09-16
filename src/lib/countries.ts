export interface CountryConfig {
  code: string;
  name: string;
  dialCode: string;
  flag: string;
  currency: string;
  currencySymbol: string;
  priceMultiplier: number; // relative to USD baseline or standard local tier
}

export const COUNTRIES: CountryConfig[] = [
  {
    code: "IN",
    name: "India",
    dialCode: "+91",
    flag: "🇮🇳",
    currency: "INR",
    currencySymbol: "₹",
    priceMultiplier: 1.0,
  },
  {
    code: "US",
    name: "United States",
    dialCode: "+1",
    flag: "🇺🇸",
    currency: "USD",
    currencySymbol: "$",
    priceMultiplier: 1.0,
  },
  {
    code: "GB",
    name: "United Kingdom",
    dialCode: "+44",
    flag: "🇬🇧",
    currency: "GBP",
    currencySymbol: "£",
    priceMultiplier: 0.8,
  },
  {
    code: "AE",
    name: "United Arab Emirates",
    dialCode: "+971",
    flag: "🇦🇪",
    currency: "AED",
    currencySymbol: "AED ",
    priceMultiplier: 3.67,
  },
  {
    code: "CA",
    name: "Canada",
    dialCode: "+1",
    flag: "🇨🇦",
    currency: "CAD",
    currencySymbol: "CA$",
    priceMultiplier: 1.35,
  },
  {
    code: "AU",
    name: "Australia",
    dialCode: "+61",
    flag: "🇦🇺",
    currency: "AUD",
    currencySymbol: "A$",
    priceMultiplier: 1.5,
  },
  {
    code: "DE",
    name: "Germany",
    dialCode: "+49",
    flag: "🇩🇪",
    currency: "EUR",
    currencySymbol: "€",
    priceMultiplier: 0.92,
  },
  {
    code: "SG",
    name: "Singapore",
    dialCode: "+65",
    flag: "🇸🇬",
    currency: "SGD",
    currencySymbol: "S$",
    priceMultiplier: 1.35,
  },
  {
    code: "OTHER",
    name: "Other / International",
    dialCode: "+1",
    flag: "🌐",
    currency: "USD",
    currencySymbol: "$",
    priceMultiplier: 1.0,
  },
];

export function getCountryByName(name?: string): CountryConfig {
  if (!name) return COUNTRIES[0]; // Default India
  const found = COUNTRIES.find((c) => c.name.toLowerCase() === name.toLowerCase());
  return found || (name.toLowerCase().includes("india") ? COUNTRIES[0] : COUNTRIES[1]);
}

export function formatCurrencyPrice(amountInr: number, amountUsd: number, countryName?: string): { formatted: string; symbol: string; amount: number; currency: string } {
  const country = getCountryByName(countryName);
  if (country.currency === "INR") {
    return {
      formatted: `₹${amountInr.toLocaleString("en-IN")}`,
      symbol: "₹",
      amount: amountInr,
      currency: "INR",
    };
  }
  if (country.currency === "USD") {
    return {
      formatted: `$${amountUsd}`,
      symbol: "$",
      amount: amountUsd,
      currency: "USD",
    };
  }
  // For other currencies, compute based on USD baseline
  const localAmount = Math.round(amountUsd * country.priceMultiplier);
  return {
    formatted: `${country.currencySymbol}${localAmount.toLocaleString()}`,
    symbol: country.currencySymbol,
    amount: localAmount,
    currency: country.currency,
  };
}
