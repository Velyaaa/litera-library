import { defineConfig } from "vite";
export default defineConfig({
  server: {
    proxy: Object.fromEntries(
      [
        "/reading",
        "/auth",
        "/users",
        "/books",
        "/admin/books",
        "/admin/accounts",
        "/admin/users",
        "/admin/overview",
        "/admin/activity",
        "/admin/reviews",
        "/admin/storage-cleanup",
      ].map((path) => [path, "http://127.0.0.1:8000"]),
    ),
  },
  build: { outDir: "dist" },
});
