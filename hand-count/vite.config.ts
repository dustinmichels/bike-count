import vue from "@vitejs/plugin-vue";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";
import { countsApi } from "./server/api.ts";

const repoRoot = fileURLToPath(new URL("..", import.meta.url));

export default defineConfig({
  plugins: [vue(), countsApi(repoRoot)],
  // MapLibre loads its worker from a file next to itself (import.meta.url); pre-bundling moves it away.
  optimizeDeps: { exclude: ["maplibre-gl"] },
  // Serve clips directly: vid_samples/train/x.mp4 -> /train/x.mp4 (with range requests for seeking).
  publicDir: fileURLToPath(new URL("../vid_samples", import.meta.url)),
});
