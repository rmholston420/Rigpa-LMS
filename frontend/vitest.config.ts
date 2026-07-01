/// <reference types="node" />
import { defineConfig } from "vitest/config";
import path from "node:path";

// Vitest config for Rigpa-LMS frontend.
//
// - jsdom environment for React component tests.
// - Path aliases mirror tsconfig.json / vite.config.ts.
// - Global setup file wires @testing-library/jest-dom matchers.
export default defineConfig({
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./tests/setup.ts"],
    include: ["tests/**/*.{test,spec}.{ts,tsx}"],
    css: false,
  },
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "src"),
      "@sdk": path.resolve(__dirname, "src/sdk/index.ts"),
    },
  },
});
