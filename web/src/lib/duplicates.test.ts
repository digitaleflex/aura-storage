import { describe, it, expect } from "vitest";
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";

describe("no duplicate format functions outside lib/format.ts", () => {
  it("formatBytes is only defined in lib/format.ts", () => {
    const srcDir = join(process.cwd(), "src");
    const files: string[] = [];
    function walk(dir: string) {
      for (const entry of readdirSync(dir, { withFileTypes: true })) {
        const full = join(dir, entry.name);
        if (entry.isDirectory()) walk(full);
        else if (entry.name.endsWith(".ts") || entry.name.endsWith(".tsx")) {
          if (full.includes("lib/format.ts")) return;
          files.push(full);
        }
      }
    }
    walk(srcDir);
    for (const file of files) {
      const content = readFileSync(file, "utf-8");
      // Check for function definitions named formatBytes (not imports or calls)
      const regex = /(?:function|const|let|var)\s+formatBytes\b/;
      if (regex.test(content)) {
        throw new Error(`Duplicate formatBytes found in ${file}`);
      }
    }
    expect(true).toBe(true);
  });
});
