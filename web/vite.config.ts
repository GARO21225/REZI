import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// Application servie sous /pro/ par nginx (même domaine que l'API : pas de CORS).
export default defineConfig({
  base: "/pro/",
  plugins: [react(), tailwindcss()],
  server: { proxy: { "/api": "http://localhost:8000", "/uploads": "http://localhost:8000" } },
  build: { chunkSizeWarningLimit: 1500 },
  test: { environment: "jsdom", globals: true, setupFiles: ["./src/test/setup.ts"] },
});
