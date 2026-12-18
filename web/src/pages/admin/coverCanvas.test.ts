import { afterEach, describe, expect, it, vi } from "vitest";
import { createTrailingDebounce, wrapWords } from "./coverCanvas";

function mockContext(charWidth = 10): CanvasRenderingContext2D {
  return {
    measureText: (text: string) => ({ width: text.length * charWidth }),
  } as unknown as CanvasRenderingContext2D;
}

describe("createTrailingDebounce", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("runs once for a burst of calls", () => {
    vi.useFakeTimers();
    const debounce = createTrailingDebounce(100);
    const run = vi.fn();
    debounce.schedule(run);
    vi.advanceTimersByTime(50);
    debounce.schedule(run);
    vi.advanceTimersByTime(50);
    debounce.schedule(run);
    expect(run).not.toHaveBeenCalled();
    vi.advanceTimersByTime(100);
    expect(run).toHaveBeenCalledTimes(1);
  });

  it("drops the pending call when cancelled", () => {
    vi.useFakeTimers();
    const debounce = createTrailingDebounce(100);
    const run = vi.fn();
    debounce.schedule(run);
    debounce.cancel();
    vi.advanceTimersByTime(200);
    expect(run).not.toHaveBeenCalled();
  });
});

describe("wrapWords", () => {
  it("keeps a word that fits on a single line", () => {
    const lines = wrapWords(mockContext(), [{ text: "Dune", color: "#fff" }], 100);
    expect(lines).toHaveLength(1);
    expect(lines[0]?.words.map((word) => word.text)).toEqual(["Dune"]);
  });

  it("hard-breaks a single word wider than the box", () => {
    const ctx = mockContext();
    const boxWidth = 100;
    const title = "Anticonstitutionnellement";
    const lines = wrapWords(ctx, [{ text: title, color: "#fff" }], boxWidth);
    expect(lines.length).toBeGreaterThan(1);
    for (const line of lines) {
      expect(line.width).toBeLessThanOrEqual(boxWidth);
    }
    expect(lines.flatMap((line) => line.words.map((word) => word.text)).join("")).toBe(title);
  });
});
