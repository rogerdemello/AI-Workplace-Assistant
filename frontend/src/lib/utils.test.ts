import { describe, expect, it } from "vitest";
import { parseServerDate } from "@/lib/utils";

describe("parseServerDate", () => {
  it("treats naive API datetimes as UTC", () => {
    expect(parseServerDate("2026-11-28T06:30:00").toISOString()).toBe("2026-11-28T06:30:00.000Z");
    expect(parseServerDate("2026-11-28 06:30:00").toISOString()).toBe("2026-11-28T06:30:00.000Z");
  });

  it("keeps explicit zones untouched", () => {
    expect(parseServerDate("2026-11-28T06:30:00Z").toISOString()).toBe("2026-11-28T06:30:00.000Z");
    expect(parseServerDate("2026-11-28T12:00:00+05:30").toISOString()).toBe("2026-11-28T06:30:00.000Z");
  });

  it("does not shift date-only values or break on empty input", () => {
    expect(parseServerDate("2026-11-28").toISOString()).toBe("2026-11-28T00:00:00.000Z");
    expect(Number.isNaN(parseServerDate(null).getTime())).toBe(true);
  });
});
