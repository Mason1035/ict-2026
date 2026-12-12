import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";

const cloudEntry = "assets/zhishao-cloud/index.html";
export default defineConfig(({ mode }) => ({
  plugins: [vue()],
  base: "./",
  server: {
    proxy: { "/api": { target: process.env.BACKEND_URL || "http://127.0.0.1:8000", changeOrigin: true } },
  },
  // The cloud release ships a self-contained directory next to the active site's assets.
  build: mode === "cloud"
    ? { assetsDir: "assets/zhishao-cloud", copyPublicDir: false, rollupOptions: { input: cloudEntry } }
    : { rollupOptions: { input: ["index.html", cloudEntry], output: { manualChunks: { terrain: ["three"] } } } },
}));
