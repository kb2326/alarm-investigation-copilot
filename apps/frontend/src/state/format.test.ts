import { describe, expect, it } from "vitest";
import { ageText, clockText } from "./format";

const now = Date.parse("2026-12-05T12:00:00Z");
const ago = (ms: number) => new Date(now - ms).toISOString();

describe("ageText", () => {
  it("uses minutes under an hour", () => {
    expect(ageText(ago(12 * 60_000), now)).toBe("12 min");
    expect(ageText(ago(30_000), now)).toBe("0 min");
    expect(ageText(ago(59 * 60_000), now)).toBe("59 min");
  });
  it("uses hours under 48 hours", () => {
    expect(ageText(ago(5 * 3_600_000), now)).toBe("5 h");
    expect(ageText(ago(47 * 3_600_000), now)).toBe("47 h");
  });
  it("uses days from 48 hours", () => {
    expect(ageText(ago(48 * 3_600_000), now)).toBe("2 d");
    expect(ageText(ago(3 * 86_400_000), now)).toBe("3 d");
  });
  it("never goes negative when the clock is skewed", () => {
    expect(ageText(ago(-5 * 60_000), now)).toBe("0 min");
  });
});

describe("clockText", () => {
  it("formats hh:mm:ss in 24-hour time", () => {
    expect(clockText(new Date(2026, 11, 5, 15, 4, 9).getTime())).toBe("15:04:09");
    expect(clockText(new Date(2026, 11, 5, 0, 0, 0).getTime())).toBe("00:00:00");
  });
});
