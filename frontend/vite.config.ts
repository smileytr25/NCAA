import { defineConfig } from "vite";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";

// The static site (GitHub Pages: VITE_STATIC=1) lives under the repository's path and builds to its own folder;
// the Mac's build is unchanged.
export default defineConfig({
  base: process.env.VITE_BASE || "/",
  build: { outDir: process.env.VITE_OUT_DIR || "dist" },
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: {
      "/api": process.env.VITE_API_PROXY_TARGET || "http://localhost:4000"
    }
  }
});


