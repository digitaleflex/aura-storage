import { describe, expect, it } from "vitest";
import type { ObjectItem } from "../../lib/api";
import {
  CONTENT_TYPE_SUGGESTIONS,
  KIND_PILLS,
  OBJECTS_PAGE_SIZE,
  SORT_COLUMNS,
  STATUS_LABELS,
  STATUS_OPTIONS,
  dateToEpoch,
  fileKind,
  formatBytes,
  formatDateTime,
  formatDuration,
  isDeletable,
  isRestorable,
  newIdempotencyKey,
  parseSize,
  selectionSummary,
  statusVariantClass,
  typeLabel,
} from "./objectDisplay";

const DASH = "\u2014";

function item(status: string, sizeBytes = 0): ObjectItem {
  return {
    id: "obj-1",
    display_name: "fichier.txt",
    content_type: "text/plain",
    size_bytes: sizeBytes,
    checksum_sha256: "abc",
    status,
    folder_id: null,
    created_at: 0,
    updated_at: 0,
  };
}

describe("page constants", () => {
  it("keeps the page size and the exact preset values", () => {
    expect(OBJECTS_PAGE_SIZE).toBe(50);
    expect(STATUS_OPTIONS).toHaveLength(8);
    expect(STATUS_OPTIONS[0]).toEqual({ value: "", label: "Tous les états" });
    expect(STATUS_OPTIONS).toContainEqual({ value: "failed", label: "Échec" });
    expect(KIND_PILLS.map((pill) => pill.id)).toEqual([
      "all",
      "image",
      "document",
      "media",
      "attention",
    ]);
    const document = KIND_PILLS.find((pill) => pill.id === "document");
    expect(document?.types).toContain("application/pdf");
    expect(document?.types).toContain("text/*");
    expect(document?.status).toBe("");
    const attention = KIND_PILLS.find((pill) => pill.id === "attention");
    expect(attention).toMatchObject({ types: "", status: "failed" });
    expect(CONTENT_TYPE_SUGGESTIONS).toHaveLength(9);
    expect(CONTENT_TYPE_SUGGESTIONS).toContain("application/pdf");
    expect(SORT_COLUMNS.map((column) => column.field)).toEqual([
      "display_name",
      "size_bytes",
      "created_at",
    ]);
    expect(SORT_COLUMNS.map((column) => column.firstOrder)).toEqual([
      "asc",
      "desc",
      "desc",
    ]);
    expect(STATUS_LABELS.available).toBe("Disponible");
    expect(STATUS_LABELS.deleted).toBe("Supprimé");
    expect(STATUS_LABELS.verifying).toBe("Vérification\u2026");
  });
});

// These two helpers intentionally keep the ObjectsPage copies: their output
// differs from lib/format.ts (invalid size, rounding, hour format), so the
// tests below pin the copied behaviour instead of the lib behaviour.
describe("formatBytes (ObjectsPage copy)", () => {
  it("renders unknown sizes as 'taille inconnue'", () => {
    expect(formatBytes(-1)).toBe("taille inconnue");
    expect(formatBytes(Number.NaN)).toBe("taille inconnue");
    expect(formatBytes(Number.POSITIVE_INFINITY)).toBe("taille inconnue");
  });
  it("formats zero and binary units with one decimal", () => {
    expect(formatBytes(0)).toBe("0 o");
    expect(formatBytes(1)).toBe("1 o");
    expect(formatBytes(512)).toBe("512 o");
    expect(formatBytes(1024)).toBe("1.0 Ko");
    expect(formatBytes(1536)).toBe("1.5 Ko");
    expect(formatBytes(5 * 1024 * 1024)).toBe("5.0 Mo");
  });
});

describe("formatDuration (ObjectsPage copy)", () => {
  it("returns a dash for non-positive or invalid input", () => {
    expect(formatDuration(0)).toBe(DASH);
    expect(formatDuration(-5)).toBe(DASH);
    expect(formatDuration(Number.NaN)).toBe(DASH);
    expect(formatDuration(Number.POSITIVE_INFINITY)).toBe(DASH);
  });
  it("rounds to the nearest second and uses h:mm:ss past an hour", () => {
    expect(formatDuration(0.4)).toBe("0:00");
    expect(formatDuration(42)).toBe("0:42");
    expect(formatDuration(42.6)).toBe("0:43");
    expect(formatDuration(59)).toBe("0:59");
    expect(formatDuration(60)).toBe("1:00");
    expect(formatDuration(3599)).toBe("59:59");
    expect(formatDuration(3600)).toBe("1:00:00");
    expect(formatDuration(3660)).toBe("1:01:00");
  });
});

describe("formatDateTime", () => {
  it("renders undefined, non-finite and non-positive epochs as a dash", () => {
    expect(formatDateTime(undefined)).toBe(DASH);
    expect(formatDateTime(0)).toBe(DASH);
    expect(formatDateTime(-1)).toBe(DASH);
    expect(formatDateTime(Number.NaN)).toBe(DASH);
  });
  it("formats a valid epoch (2026-01-15 midday UTC)", () => {
    const label = formatDateTime(1768478400);
    expect(label).not.toBe(DASH);
    expect(label).toContain("2026");
  });
});

describe("dateToEpoch", () => {
  it("returns undefined for blank or invalid input", () => {
    expect(dateToEpoch("")).toBeUndefined();
    expect(dateToEpoch("not-a-date")).toBeUndefined();
  });
  it("maps a date value to the local start of day by default", () => {
    const start = dateToEpoch("2026-01-15");
    expect(start).toBe(Math.floor(new Date("2026-01-15T00:00:00").getTime() / 1000));
    expect(dateToEpoch("2026-01-15", false)).toBe(start);
    const date = new Date((start ?? 0) * 1000);
    expect(date.getHours()).toBe(0);
    expect(date.getMinutes()).toBe(0);
    expect(date.getSeconds()).toBe(0);
  });
  it("maps endOfDay to the last local second of the day", () => {
    const start = dateToEpoch("2026-01-15");
    const end = dateToEpoch("2026-01-15", true);
    expect(end).toBe((start ?? 0) + 86399);
    const date = new Date((end ?? 0) * 1000);
    expect(date.getHours()).toBe(23);
    expect(date.getMinutes()).toBe(59);
    expect(date.getSeconds()).toBe(59);
  });
});

describe("parseSize", () => {
  it("returns undefined for blank, negative or non-numeric input", () => {
    expect(parseSize("")).toBeUndefined();
    expect(parseSize("   ")).toBeUndefined();
    expect(parseSize("-1")).toBeUndefined();
    expect(parseSize("abc")).toBeUndefined();
    expect(parseSize("Infinity")).toBeUndefined();
  });
  it("trims and floors valid counts", () => {
    expect(parseSize("0")).toBe(0);
    expect(parseSize("1024")).toBe(1024);
    expect(parseSize(" 42 ")).toBe(42);
    expect(parseSize("12.9")).toBe(12);
    expect(parseSize("1e3")).toBe(1000);
  });
});

describe("selectionSummary", () => {
  it("returns an empty string when nothing is selected", () => {
    expect(selectionSummary(0, 0)).toBe("");
    expect(selectionSummary(-1, -2)).toBe("");
  });
  it("agrees in singular and plural, joining both parts", () => {
    expect(selectionSummary(1, 0)).toBe("1 fichier");
    expect(selectionSummary(2, 0)).toBe("2 fichiers");
    expect(selectionSummary(0, 1)).toBe("1 dossier sélectionné");
    expect(selectionSummary(0, 3)).toBe("3 dossiers sélectionnés");
    expect(selectionSummary(1, 1)).toBe("1 fichier \u00b7 1 dossier sélectionné");
    expect(selectionSummary(2, 2)).toBe("2 fichiers \u00b7 2 dossiers sélectionnés");
  });
});

describe("isRestorable / isDeletable", () => {
  it("restores only deleted rows with a non-negative size", () => {
    expect(isRestorable(item("deleted", 0))).toBe(true);
    expect(isRestorable(item("deleted", 100))).toBe(true);
    expect(isRestorable(item("deleted", -1))).toBe(false);
    expect(isRestorable(item("available", 0))).toBe(false);
    expect(isRestorable(item("pending", 0))).toBe(false);
    expect(isRestorable(item("failed", 0))).toBe(false);
    expect(isRestorable(item("purging", 0))).toBe(false);
  });
  it("deletes only available or pending rows", () => {
    expect(isDeletable(item("available"))).toBe(true);
    expect(isDeletable(item("pending"))).toBe(true);
    for (const status of ["deleted", "verifying", "failed", "expired", "aborted", "purging", ""]) {
      expect(isDeletable(item(status))).toBe(false);
    }
  });
});

describe("fileKind", () => {
  it("classifies the representative content types", () => {
    expect(fileKind("application/pdf")).toBe("pdf");
    expect(fileKind("Application/PDF")).toBe("pdf");
    expect(fileKind("audio/mpeg")).toBe("audio");
    expect(fileKind("image/png")).toBe("image");
    expect(fileKind("video/mp4")).toBe("video");
    expect(fileKind("application/zip")).toBe("archive");
    expect(fileKind("application/gzip")).toBe("archive");
    expect(fileKind("application/x-tar")).toBe("archive");
    expect(fileKind("text/plain")).toBe("doc");
    expect(fileKind("application/msword")).toBe("doc");
    expect(
      fileKind("application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    ).toBe("doc");
    expect(
      fileKind("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    ).toBe("doc");
    expect(
      fileKind("application/vnd.openxmlformats-officedocument.presentationml.presentation"),
    ).toBe("doc");
    expect(fileKind("application/json")).toBe("other");
    expect(fileKind("application/octet-stream")).toBe("other");
    expect(fileKind("")).toBe("other");
  });
});

describe("typeLabel", () => {
  it("labels the representative content types", () => {
    expect(typeLabel("application/pdf")).toBe("PDF");
    expect(typeLabel("image/jpeg")).toBe("Image");
    expect(typeLabel("audio/mpeg")).toBe("Audio");
    expect(typeLabel("video/mp4")).toBe("Vidéo");
    expect(typeLabel("application/zip")).toBe("Archive");
    expect(typeLabel("application/vnd.ms-excel")).toBe("Excel");
    expect(
      typeLabel("application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    ).toBe("Word");
    expect(typeLabel("application/msword")).toBe("Word");
    expect(
      typeLabel("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    ).toBe("Excel");
    expect(typeLabel("application/vnd.ms-powerpoint")).toBe("PowerPoint");
    expect(
      typeLabel("application/vnd.openxmlformats-officedocument.presentationml.presentation"),
    ).toBe("PowerPoint");
    expect(typeLabel("application/json")).toBe("JSON");
    expect(typeLabel("text/csv")).toBe("CSV");
    expect(typeLabel("text/plain")).toBe("Texte");
    expect(typeLabel("application/octet-stream")).toBe("Binaire");
  });
  it("falls back to the raw subtype, then to the whole value", () => {
    expect(typeLabel("application/x-custom")).toBe("x-custom");
    expect(typeLabel("custom")).toBe("custom");
    expect(typeLabel("")).toBe("");
  });
});

describe("statusVariantClass", () => {
  it("maps every known status and defaults unknown ones to neutral", () => {
    expect(statusVariantClass("available")).toBe("status status-ok");
    expect(statusVariantClass("pending")).toBe("status status-warn");
    expect(statusVariantClass("verifying")).toBe("status status-warn");
    expect(statusVariantClass("failed")).toBe("status status-error");
    expect(statusVariantClass("deleted")).toBe("status status-muted");
    expect(statusVariantClass("purging")).toBe("status");
    expect(statusVariantClass("expired")).toBe("status");
    expect(statusVariantClass("aborted")).toBe("status");
    expect(statusVariantClass("")).toBe("status");
    expect(statusVariantClass("unknown")).toBe("status");
  });
});

describe("newIdempotencyKey", () => {
  it("returns a non-empty unique key on every call", () => {
    const keys = new Set(Array.from({ length: 100 }, () => newIdempotencyKey()));
    expect(keys.size).toBe(100);
    for (const key of keys) expect(key.length).toBeGreaterThan(0);
  });
});
