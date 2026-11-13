import { defineConfig } from "vite";

export default defineConfig(({ command, isPreview }) => ({
  // GitHub Pages serves the site under the repository name; `npm run dev` stays at /; preview serves the build, so it uses the same base.
  base: command === "build" || isPreview ? "/Gaudi-Inspired-Bike-Canopy/" : "/",
  test: { environment: "node", include: ["tests/**/*.test.ts"] },
}));
