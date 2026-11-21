import { expect, it } from "vitest";
import { formatMetric } from "../lib/metrics";
it("distinguishes unscored from measured zero", () => {
  expect(formatMetric(null)).toBe("Not scored");
  expect(formatMetric(undefined)).toBe("Not scored");
  expect(formatMetric(Number.NaN)).toBe("Not scored");
  expect(formatMetric(0)).toBe("0.0%");
  expect(formatMetric(.75)).toBe("75.0%");
});
