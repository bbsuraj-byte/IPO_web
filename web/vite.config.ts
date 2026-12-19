import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev: the React app on :5173 talks to the FastAPI server on :8000 through this proxy.
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { "/api": "http://127.0.0.1:8000" } },
  build: { outDir: "dist", chunkSizeWarningLimit: 2000 },
});
