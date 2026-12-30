import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";
import { readFileSync } from "node:fs";

// 开发、预览和发布共用地址与端口，冲突时禁止自动递增。
const { host, port } = JSON.parse(
  readFileSync(new URL("./serve.json", import.meta.url), "utf8").replace(/^\uFEFF/, ""),
);

export default defineConfig({
  plugins: [vue()],
  base: "./",
  server: { host, port, strictPort: true },
  preview: { host, port, strictPort: true },
  build: { target: "chrome100" },
});
