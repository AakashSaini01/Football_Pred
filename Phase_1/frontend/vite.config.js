import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development, /api calls go to the Flask server on port 5000.
export default defineConfig({
  plugins: [react()],
  envDir: "..",
  server: { proxy: { "/api": "http://127.0.0.1:5000" } },
});
