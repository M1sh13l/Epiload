import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { UiProvider } from "./ui";
import "@fontsource-variable/inter";
import "./styles.css";
try { document.documentElement.dataset.theme = localStorage.getItem("epiload-theme") || "light"; } catch { /* storage unavailable */ }

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <UiProvider>
      <App />
    </UiProvider>
  </StrictMode>,
);
