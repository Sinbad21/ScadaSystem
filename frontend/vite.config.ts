import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev server on :3000 (matches the backend CORS allow-list). The API base URL
// is read at build/runtime from VITE_API_BASE (defaults to http://localhost:8000).
export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000,
    host: true,
  },
  preview: {
    port: 3000,
    host: true,
  },
});
