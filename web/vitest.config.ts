import { defineConfig } from "vitest/config";

// Unit tests live next to the code they exercise (*.test.ts). They target the
// pure helpers only (model.ts, format.ts): no DOM, no React, no network.
export default defineConfig({
  test: {
    environment: "node",
    include: ["src/**/*.test.ts"],
    reporters: ["default"],
    coverage: {
      provider: "v8",
      include: ["src/lib/**/*.{ts,tsx}"],
      reporter: ["text", "lcov"],
      // Ratchet: raise this floor with every PR that improves coverage, never
      // lower it (measured 40.25% lines when the gate was introduced, #474).
      thresholds: { lines: 40 },
    },
  },
});
