import { expect, test } from "vitest";
import { amount } from "./api";
test("display retains precision", () => {
  expect(amount("-12000.005")).toBe("-12,000.005");
  expect(amount("0")).toBe("0.00");
  expect(amount(null)).toBe("—");
});
