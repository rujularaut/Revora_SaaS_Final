import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react-swc";
import path from "path";
import { componentTagger } from "lovable-tagger";
import { securityHeaders, securityHeadersPlugin } from "./security-headers";

// https://vitejs.dev/config/
export default defineConfig(({ mode }) => {
  // The same address as in src/lib/api.ts.
  const apiBaseUrl = loadEnv(mode, process.cwd(), "VITE_").VITE_API_BASE_URL || "http://localhost:8000/api/v1";
  return {
  base: "/",
  server: {
    host: "::",
    port: 5173,
    hmr: {
      overlay: false,
    },
  },
  // `npm run preview` shows the build with the headers that a real host should send.
  preview: { headers: securityHeaders(apiBaseUrl) },
  plugins: [react(), mode === "development" && componentTagger(), securityHeadersPlugin(apiBaseUrl)].filter(Boolean),
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
    dedupe: ["react", "react-dom", "react/jsx-runtime", "react/jsx-dev-runtime", "@tanstack/react-query", "@tanstack/query-core"],
  },
  };
});
