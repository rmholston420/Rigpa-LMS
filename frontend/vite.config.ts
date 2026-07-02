/// <reference types="node" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import path from "node:path";

// Vite 6 config for the Rigpa-LMS kernel shell.
//
// ADR-010 requires that every plugin route be code-split so disabling
// a plugin removes its bundle. We rely on Rollup's default dynamic-import
// chunking (the `lazy: () => import(...)` calls in each plugin's
// RigpaFrontendPlugin.routes) plus an explicit manualChunks rule that
// groups everything under `src/plugins/<name>/` into a `plugin-<name>`
// chunk. That gives us:
//
//   dist/assets/plugin-knowsys-*.js
//
// which the Slice 2.8 acceptance step greps for.
export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "src"),
      "@sdk": path.resolve(__dirname, "src/sdk/index.ts"),
    },
  },
  build: {
    target: "es2022",
    sourcemap: false,
    rollupOptions: {
      output: {
        manualChunks(id) {
          const match = id.match(/\/src\/plugins\/([^/]+)\//);
          if (match) {
            return `plugin-${match[1]}`;
          }
          return undefined;
        },
      },
    },
  },
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://localhost:8000",
        changeOrigin: true,
      },
      // POST /magi/council is mounted at ROOT (no /api/v1 prefix), so it
      // needs its own proxy rule or it hits the Vite dev server and 404s.
      "/magi": {
        target: "http://localhost:8000",
        changeOrigin: true,
      },
    },
  },
});
