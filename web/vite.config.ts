import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// 개발 서버는 /api를 board-api로 넘긴다. 앱은 항상 같은 출처의 /api만 부른다.
const apiTarget = process.env.BOARD_API ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/api": { target: apiTarget, changeOrigin: true },
    },
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
  },
});
