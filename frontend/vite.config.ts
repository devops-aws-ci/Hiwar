import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { VitePWA } from "vite-plugin-pwa";
import { fileURLToPath, URL } from "node:url";

// Dev server proxies the API (HTTP + WebSocket) and uploaded files to the
// FastAPI backend, so the app works without CORS or VITE_API_URL in dev.
// VITE_PROXY_TARGET overrides the target; VITE_PORT the dev port (8080).
const proxyTarget = process.env.VITE_PROXY_TARGET ?? "http://127.0.0.1:8010";
const devPort = Number(process.env.VITE_PORT) || 8080;

export default defineConfig({
  plugins: [
    react(),
    // Installable PWA (same plugin as tikka.io). Only the app shell is
    // precached: API responses, WebSocket and uploaded files always hit the
    // network (no stale messages, no private files in the cache).
    VitePWA({
      registerType: "autoUpdate",
      includeAssets: ["favicon.svg", "apple-touch-icon.png"],
      workbox: {
        globPatterns: ["**/*.{js,css,html,svg,png,woff2}"],
        navigateFallback: "/index.html",
        navigateFallbackDenylist: [/^\/api\//, /^\/uploads\//],
        cleanupOutdatedCaches: true,
      },
      manifest: {
        name: "Hiwar — Messagerie d'équipe",
        short_name: "Hiwar",
        description: "Messagerie d'équipe : canaux, messages directs, fils, recherche et import d'historique.",
        lang: "fr",
        start_url: "/",
        scope: "/",
        display: "standalone",
        theme_color: "#3f0e40",
        background_color: "#ffffff",
        icons: [
          { src: "/icons/pwa-192.png", sizes: "192x192", type: "image/png" },
          { src: "/icons/pwa-512.png", sizes: "512x512", type: "image/png" },
          { src: "/icons/pwa-maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
        ],
      },
    }),
  ],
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
