export const formatMetric = (value: number | null | undefined) =>
  value == null || !Number.isFinite(value) ? "Not scored" : `${(value * 100).toFixed(1)}%`;
