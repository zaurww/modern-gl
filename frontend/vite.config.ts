// The bundle goes into the Python package: the program runs it without Node (D-new).
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  build: {
    outDir: "../src/modern_gl/web/static",
    emptyOutDir: true,
    modulePreload: { polyfill: false }, // an inline script would break the CSP
  },
  server: { proxy: { "/api": "http://127.0.0.1:8765", "/style.css": "http://127.0.0.1:8765" } },
});
