import { describe, expect, it } from "vitest";
import { cueAt, formatMediaTime, parseThumbnailVtt } from "./thumbnailTrack";

const VTT = `WEBVTT

00:00:00.000 --> 00:00:10.000
thumbnails.webp#xywh=0,0,160,90

00:00:10.000 --> 00:00:20.000
thumbnails.webp#xywh=160,0,160,90

00:00:20.000 --> 00:00:30.000
thumbnails.webp#xywh=0,90,160,90
`;

describe("parseThumbnailVtt", () => {
  it("parses cues with their tile rectangle", () => {
    const cues = parseThumbnailVtt(VTT);
    expect(cues).toHaveLength(3);
    expect(cues[1] ?? null).toMatchObject({ start: 10, end: 20, x: 160, y: 0, width: 160, height: 90 });
  });

  it("resolves the relative image URL against the track URL", () => {
    const cues = parseThumbnailVtt(VTT, "/api/v1/objects/o1/thumbnails.vtt");
    expect(cues[0]?.url).toBe("http://localhost/api/v1/objects/o1/thumbnails.webp");
  });

  it("skips malformed cues instead of throwing", () => {
    const broken = `WEBVTT

00:00:00.000 --> 00:00:10.000
not-an-image

00:00:10.000 --> 00:00:20.000
thumbnails.webp#xywh=1,2

00:00:20.000 --> 00:00:30.000
thumbnails.webp#xywh=0,0,160,90
`;
    const cues = parseThumbnailVtt(broken);
    expect(cues).toHaveLength(1);
    expect(cues[0]?.start).toBe(20);
  });

  it("returns nothing for an empty body", () => {
    expect(parseThumbnailVtt("")).toEqual([]);
  });
});

describe("cueAt", () => {
  const cues = parseThumbnailVtt(VTT);

  it("finds the covering cue", () => {
    expect(cueAt(cues, 14)?.start).toBe(10);
  });

  it("keeps the preceding cue on an exact end boundary", () => {
    expect(cueAt(cues, 20)?.start).toBe(20);
  });

  it("returns null before the first cue or for invalid time", () => {
    expect(cueAt(cues, Number.NaN)).toBeNull();
    expect(cueAt([], 3)).toBeNull();
  });
});

describe("formatMediaTime", () => {
  it("formats minutes and hours", () => {
    expect(formatMediaTime(42)).toBe("0:42");
    expect(formatMediaTime(3661)).toBe("1:01:01");
    expect(formatMediaTime(Number.NaN)).toBe("0:00");
  });
});
