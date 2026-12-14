import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath, URL } from "node:url";

// Dev server proxies the API (HTTP + WebSocket) and uploaded files to the
// FastAPI backend, so the app works without CORS or VITE_API_URL in dev.
// VITE_PROXY_TARGET overrides the target; VITE_PORT the dev port (8080).
const proxyTarget = process.env.VITE_PROXY_TARGET ?? "http://127.0.0.1:8010";
const devPort = Number(process.env.VITE_PORT) || 8080;

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
  },
  server: {
    host: true,
    port: devPort,
    proxy: {
      "/api": { target: proxyTarget, ws: true },
      "/uploads": proxyTarget,
    },
  },
});
