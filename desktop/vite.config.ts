import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { resolve } from "node:path";

export default defineConfig({
  plugins: [react()],
  base: "./", // relative asset paths: works under /ui (native runner) and in Tauri
  clearScreen: false,
  server: { port: 5173, strictPort: true },
  build: {
    target: "es2022",
    rollupOptions: {
      input: { main: resolve(__dirname, "index.html"), ticker: resolve(__dirname, "ticker.html"), popup: resolve(__dirname, "popup.html") },
    },
  },
});
