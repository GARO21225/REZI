import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/instrument-sans";   // police de l'interface (OFL-1.1), hébergée dans l'appli
import "@fontsource/playfair-display/latin-600.css";   // titres et chiffres, comme le site public (OFL-1.1)
import "./index.css";
import App from "./App";

createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);
