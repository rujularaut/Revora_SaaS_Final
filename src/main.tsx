import { createRoot } from "react-dom/client";
import App from "./App.tsx";
import "./index.css";
import { captureGoogleOAuthReturn } from "@/lib/googleOAuth";

captureGoogleOAuthReturn();

createRoot(document.getElementById("root")!).render(<App />);
