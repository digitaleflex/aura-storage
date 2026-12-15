import { describe, expect, it } from "vitest";
import type { CoverCandidateBook, IdentityItem, PartnerSite } from "../../lib/api";
import {
  AUDIT_PAGE_SIZE,
  ADMIN_TABS,
  bytesToGib,
  coverMatch,
  coverState,
  formatBytes,
  formatTs,
  formatTtl,
  gibToBytes,
  identityState,
  isObjectReverifyResult,
  lifecycleState,
  orphanSkipReason,
  partnerState,
  quotaChip,
  quotaPct,
  resultLabel,
  STORAGE_ORPHANS_PAGE_SIZE,
  TERMINAL_RECONCILE_LIMIT,
  UUID_PATTERN,
} from "./adminDisplay";

const LONG_DASH = "\u2014";
const GIB = 1024 ** 3;
const nowSeconds = (): number => Math.floor(Date.now() / 1000);

function makeIdentity(overrides: Partial<IdentityItem>): IdentityItem {
  return {
    id: "identity-1",
    name: "service",
    space_id: "space-1",
    application_id: "app-1",
    scopes: [],
    created_at: 0,
    expires_at: null,
    last_used_at: null,
    revoked_at: null,
    rotated_at: null,
    ...overrides,
  };
}

function makePartnerSite(identity: Partial<PartnerSite["identity"]>): PartnerSite {
  return {
    id: "partner-1",
    name: "Partner",
    site_url: "https://partner.example",
    space_id: "space-1",
    identity_id: "identity-1",
    default_ttl_seconds: null,
    notes: "",
    created_at: 0,
    updated_at: 0,
    identity: {
      name: null,
      scopes: [],
      expires_at: null,
      last_used_at: null,
      revoked_at: null,
      rotated_at: null,
      ...identity,
    },
  };
}

function makeBook(overrides: Partial<CoverCandidateBook>): CoverCandidateBook {
  return {
    object_id: "object-1",
    title: "Book",
    author: "Author",
    display_name: "Book",
    status: "pending",
    chosen_url: null,
    cover_url: null,
    emblematic_cover: false,
    candidates: [],
    ...overrides,
  };
}

describe("formatTs", () => {
  it("renders a dash for null, undefined and zero", () => {
    expect(formatTs(null)).toBe(LONG_DASH);
    expect(formatTs(undefined)).toBe(LONG_DASH);
    expect(formatTs(0)).toBe(LONG_DASH);
  });

  it("formats a timestamp as text containing the year", () => {
    const formatted = formatTs(Date.UTC(2024, 0, 15, 12, 0) / 1000);
    expect(formatted).not.toBe(LONG_DASH);
    expect(formatted).toContain("2024");
  });
});

describe("formatBytes", () => {
  it("renders a dash for invalid sizes", () => {
    expect(formatBytes(-1)).toBe(LONG_DASH);
    expect(formatBytes(Number.NaN)).toBe(LONG_DASH);
    expect(formatBytes(Number.POSITIVE_INFINITY)).toBe(LONG_DASH);
  });

  it("formats zero and small sizes without a unit change", () => {
    expect(formatBytes(0)).toBe("0 o");
    expect(formatBytes(512)).toBe("512 o");
    expect(formatBytes(99.5)).toBe("99.5 o");
  });

  it("scales through the binary units and caps at the last unit", () => {
    expect(formatBytes(1024)).toBe("1.0 Ko");
    expect(formatBytes(1536)).toBe("1.5 Ko");
    expect(formatBytes(GIB)).toBe("1.0 Go");
    expect(formatBytes(GIB * 1024)).toBe("1.0 To");
    expect(formatBytes(GIB * 1024 * 1024)).toBe("1024 To");
  });
});

describe("quotaPct and quotaChip", () => {
  it("returns null when there is no quota", () => {
    expect(quotaPct(100, null)).toBeNull();
    expect(quotaPct(100, 0)).toBeNull();
    expect(quotaPct(100, -5)).toBeNull();
    expect(quotaChip(null)).toBeNull();
  });

  it("rounds and caps the percentage", () => {
    expect(quotaPct(50, 100)).toBe(50);
    expect(quotaPct(1, 3)).toBe(33);
    expect(quotaPct(1500, 100)).toBe(999);
  });

  it("labels the warn thresholds", () => {
    expect(quotaChip(50)).toEqual({ label: "50 %", className: "chip chip-muted" });
    expect(quotaChip(79)).toEqual({ label: "79 %", className: "chip chip-muted" });
    expect(quotaChip(80)).toEqual({ label: "80 % \u00b7 proche", className: "chip chip-warn" });
    expect(quotaChip(100)).toEqual({ label: "100 % \u00b7 d\u00e9pass\u00e9", className: "chip chip-warn" });
  });
});

describe("gibToBytes and bytesToGib", () => {
  it("rejects empty and invalid gib values", () => {
    expect(gibToBytes("")).toBeNull();
    expect(gibToBytes("   ")).toBeNull();
    expect(gibToBytes("abc")).toBeNull();
    expect(gibToBytes("0")).toBeNull();
    expect(gibToBytes("-1")).toBeNull();
    expect(gibToBytes("Infinity")).toBeNull();
  });

  it("converts gib strings to bytes, trimming spaces", () => {
    expect(gibToBytes("1")).toBe(GIB);
    expect(gibToBytes(" 2 ")).toBe(2 * GIB);
    expect(gibToBytes("1.5")).toBe(Math.round(1.5 * GIB));
  });

  it("renders an empty string for missing or non-positive bytes", () => {
    expect(bytesToGib(null)).toBe("");
    expect(bytesToGib(0)).toBe("");
    expect(bytesToGib(-1)).toBe("");
  });

  it("round-trips whole and fractional gib values", () => {
    expect(bytesToGib(GIB)).toBe("1");
    expect(bytesToGib(2 * GIB)).toBe("2");
    expect(bytesToGib(Math.round(1.5 * GIB))).toBe("1.5");
    const bytes = gibToBytes("2");
    expect(bytes).toBe(2 * GIB);
    if (bytes !== null) {
      expect(bytesToGib(bytes)).toBe("2");
    }
    const gib = bytesToGib(GIB);
    expect(gibToBytes(gib)).toBe(GIB);
  });
});

describe("formatTtl", () => {
  it("renders a dash for null and zero", () => {
    expect(formatTtl(null)).toBe(LONG_DASH);
    expect(formatTtl(0)).toBe(LONG_DASH);
  });

  it("prefers hours, then minutes, then seconds", () => {
    expect(formatTtl(7200)).toBe("2 h");
    expect(formatTtl(3600)).toBe("1 h");
    expect(formatTtl(3660)).toBe("61 min");
    expect(formatTtl(120)).toBe("2 min");
    expect(formatTtl(90)).toBe("90 s");
    expect(formatTtl(45)).toBe("45 s");
  });
});

describe("lifecycleState", () => {
  it("marks only active as ok", () => {
    expect(lifecycleState("active")).toEqual({ label: "Actif", className: "chip chip-ok" });
    expect(lifecycleState("disabled")).toEqual({ label: "D\u00e9sactiv\u00e9", className: "chip chip-muted" });
    expect(lifecycleState("")).toEqual({ label: "D\u00e9sactiv\u00e9", className: "chip chip-muted" });
  });
});

describe("identityState and partnerState", () => {
  it("prioritises revocation over expiry", () => {
    const revoked = makeIdentity({ revoked_at: 10, expires_at: nowSeconds() - 3600 });
    expect(identityState(revoked)).toEqual({ label: "R\u00e9voqu\u00e9e", className: "chip chip-muted" });
  });

  it("distinguishes expired from active identities", () => {
    expect(identityState(makeIdentity({ expires_at: nowSeconds() - 1 }))).toEqual({
      label: "Expir\u00e9e",
      className: "chip chip-warn",
    });
    expect(identityState(makeIdentity({ expires_at: nowSeconds() + 3600 }))).toEqual({
      label: "Active",
      className: "chip chip-ok",
    });
    expect(identityState(makeIdentity({}))).toEqual({ label: "Active", className: "chip chip-ok" });
  });

  it("derives partner labels from its identity", () => {
    expect(partnerState(makePartnerSite({ revoked_at: 10 }))).toEqual({
      label: "Cl\u00e9 r\u00e9voqu\u00e9e",
      className: "chip chip-muted",
    });
    expect(partnerState(makePartnerSite({ expires_at: nowSeconds() - 1 }))).toEqual({
      label: "Cl\u00e9 expir\u00e9e",
      className: "chip chip-warn",
    });
    expect(partnerState(makePartnerSite({}))).toEqual({
      label: "Cl\u00e9 active",
      className: "chip chip-ok",
    });
  });
});

describe("coverMatch and coverState", () => {
  it("labels each match quality", () => {
    expect(coverMatch("exact")).toEqual({ label: "Exact", className: "chip chip-ok" });
    expect(coverMatch("title")).toEqual({ label: "Titre", className: "chip chip-muted" });
    expect(coverMatch("approx")).toEqual({ label: "Approche", className: "chip chip-warn" });
  });

  it("labels published, chosen and unchosen books", () => {
    expect(coverState(makeBook({ status: "applied" }))).toEqual({
      label: "Couverture publi\u00e9e",
      className: "chip chip-ok",
    });
    expect(coverState(makeBook({ status: "already_applied" }))).toEqual({
      label: "Couverture publi\u00e9e",
      className: "chip chip-ok",
    });
    expect(coverState(makeBook({ chosen_url: "https://example.test/cover.jpg" }))).toEqual({
      label: "Choix valid\u00e9 \u00b7 \u00e0 publier",
      className: "chip chip-warn",
    });
    expect(coverState(makeBook({}))).toEqual({ label: "Aucun choix", className: "chip chip-muted" });
  });
});

describe("resultLabel", () => {
  it("translates the stored outcomes and passes others through", () => {
    expect(resultLabel("success")).toBe("R\u00e9ussi");
    expect(resultLabel("failure")).toBe("Refus\u00e9");
    expect(resultLabel("timeout")).toBe("timeout");
    expect(resultLabel("")).toBe("");
  });
});

describe("orphanSkipReason", () => {
  it("translates known reasons and passes unknown ones through", () => {
    expect(orphanSkipReason("too recent")).toBe("\u00e9l\u00e9ment trop r\u00e9cent");
    expect(orphanSkipReason("revision key")).toBe("cl\u00e9 d'une r\u00e9vision conserv\u00e9e");
    expect(orphanSkipReason("upload still active")).toBe("envoi multipart toujours actif");
    expect(orphanSkipReason("something else")).toBe("something else");
  });
});

describe("isObjectReverifyResult", () => {
  it("accepts the structured reverify outcomes", () => {
    expect(
      isObjectReverifyResult({ id: "o1", status: "available", size_bytes: 123, checksum_sha256: "abc" }),
    ).toBe(true);
    expect(
      isObjectReverifyResult({ id: "o2", status: "suspect", size_bytes: 0, checksum_sha256: "" }),
    ).toBe(true);
  });

  it("rejects non-objects and malformed results", () => {
    expect(isObjectReverifyResult(null)).toBe(false);
    expect(isObjectReverifyResult(undefined)).toBe(false);
    expect(isObjectReverifyResult("o1")).toBe(false);
    expect(isObjectReverifyResult(42)).toBe(false);
    expect(isObjectReverifyResult({})).toBe(false);
    expect(
      isObjectReverifyResult({ id: "o1", status: "deleted", size_bytes: 1, checksum_sha256: "abc" }),
    ).toBe(false);
    expect(
      isObjectReverifyResult({ id: "o1", status: "available", size_bytes: "1", checksum_sha256: "abc" }),
    ).toBe(false);
    expect(
      isObjectReverifyResult({ id: 1, status: "available", size_bytes: 1, checksum_sha256: "abc" }),
    ).toBe(false);
  });
});

describe("admin constants", () => {
  it("keeps the page sizes and tab ids stable", () => {
    expect(AUDIT_PAGE_SIZE).toBe(50);
    expect(TERMINAL_RECONCILE_LIMIT).toBe(500);
    expect(STORAGE_ORPHANS_PAGE_SIZE).toBe(5000);
    expect(ADMIN_TABS.map((tab) => tab.id)).toEqual([
      "overview",
      "audit",
      "apps",
      "buckets",
      "identities",
      "partners",
      "covers",
    ]);
  });

  it("matches canonical uuids only", () => {
    expect(UUID_PATTERN.test("123e4567-e89b-12d3-a456-426614174000")).toBe(true);
    expect(UUID_PATTERN.test("not-a-uuid")).toBe(false);
    expect(UUID_PATTERN.test("")).toBe(false);
  });
});
