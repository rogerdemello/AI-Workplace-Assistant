import { describe, expect, it } from "vitest";
import {
  barWidth,
  buildQuestionPayload,
  enpsBand,
  formatPercent,
  newBuilderQuestion,
  scaleBounds,
  sparklinePoints,
  validateBuilder,
} from "./survey-builder";

describe("survey builder", () => {
  it("validates title, questions and choice options", () => {
    expect(validateBuilder("", [])).toHaveLength(2);
    const q = { ...newBuilderQuestion("choice"), text: "Pick", options: ["a", "A"] };
    expect(validateBuilder("T", [q]).join(" ")).toMatch(/duplicate/);
    const q2 = { ...newBuilderQuestion("choice"), text: "Pick", options: ["a", ""] };
    expect(validateBuilder("T", [q2]).join(" ")).toMatch(/two options/);
    const ok = { ...newBuilderQuestion("rating"), text: "How was it?" };
    expect(validateBuilder("T", [ok])).toEqual([]);
  });

  it("builds the backend payload per question type", () => {
    const qs = [
      { ...newBuilderQuestion("rating"), text: " A " },
      { ...newBuilderQuestion("nps"), text: "B" },
      { ...newBuilderQuestion("choice"), text: "C", options: [" x ", "", "y"] },
      { ...newBuilderQuestion("text"), text: "D", required: false },
    ];
    const payload = buildQuestionPayload(qs);
    expect(payload[0]).toMatchObject({ id: "q1", type: "rating", min: 1, max: 5, question: "A" });
    expect(payload[1]).toMatchObject({ id: "q2", type: "nps", min: 0, max: 10 });
    expect(payload[2]).toMatchObject({ id: "q3", type: "choice", options: ["x", "y"] });
    expect(payload[3]).toMatchObject({ id: "q4", type: "text", required: false });
  });

  it("falls back to the legacy 0-10 range", () => {
    expect(scaleBounds({ type: "rating" })).toEqual({ min: 0, max: 10 });
    expect(scaleBounds({ type: "rating", min: 1, max: 5 })).toEqual({ min: 1, max: 5 });
  });

  it("classifies eNPS and formats helpers", () => {
    expect(enpsBand(45)).toBe("positive");
    expect(enpsBand(10)).toBe("neutral");
    expect(enpsBand(-5)).toBe("negative");
    expect(formatPercent(1, 0)).toBe("—");
    expect(formatPercent(3, 4)).toBe("75%");
    expect(formatPercent(9, 4)).toBe("100%");
    expect(barWidth(0, 10)).toBe(0);
    expect(barWidth(10, 10)).toBe(100);
    expect(barWidth(1, 100)).toBe(4);
  });

  it("builds sparkline points and skips nulls", () => {
    expect(sparklinePoints([null, 50, 100], 100, 40)).toBe("50.0,20.0 100.0,0.0");
    expect(sparklinePoints([], 100, 40)).toBe("");
  });
});
