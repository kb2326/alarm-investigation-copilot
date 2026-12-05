import { afterEach, describe, expect, it } from "vitest";
import { apiBaseUrl } from "./config";

describe("apiBaseUrl", () => {
  afterEach(() => {
    delete window.__APP_CONFIG__;
  });

  it("is empty when no runtime config is loaded", () => {
    delete window.__APP_CONFIG__;
    expect(apiBaseUrl()).toBe("");
  });

  it("strips a trailing slash", () => {
    window.__APP_CONFIG__ = { apiBaseUrl: "http://x:8080/" };
    expect(apiBaseUrl()).toBe("http://x:8080");
  });
});
