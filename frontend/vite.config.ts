// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    // Local development only: docker-compose serves everything from FastAPI on one origin.
    proxy: { "/api": "http://localhost:8000" },
  },
});
