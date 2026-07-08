import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    // Local development only: docker-compose serves everything from FastAPI on one origin.
    proxy: { "/api": "http://localhost:8000" },
  },
});
