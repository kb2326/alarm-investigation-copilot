// @vitest-environment node
import { describe, expect, it } from "vitest";
import { refuseUnlessConfirmed } from "./guard";

describe("refuseUnlessConfirmed", () => {
  it("refuses a live target without DEMO_CONFIRM=1", () => {
    expect(() => refuseUnlessConfirmed(true, undefined)).toThrow(
      "refusing a live take without DEMO_CONFIRM=1",
    );
    expect(() => refuseUnlessConfirmed(true, "0")).toThrow();
  });
  it("allows a confirmed live take and any scripted run", () => {
    expect(() => refuseUnlessConfirmed(true, "1")).not.toThrow();
    expect(() => refuseUnlessConfirmed(false, undefined)).not.toThrow();
  });
});
