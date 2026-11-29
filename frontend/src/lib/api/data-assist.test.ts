import { describe, expect, it } from "vitest";
import { parseAttendanceSummary, parseCareer, parseLatestPayslip, parseNextHoliday } from "./data-assist";

describe("data assist parsers", () => {
  it("parses attendance summary tolerantly", () => {
    expect(parseAttendanceSummary(null)).toBeNull();
    const s = parseAttendanceSummary({ month: "2026-11", has_data: true, days_worked: 10.5, working_days_in_month: 20, avg_hours: 8.2 });
    expect(s).toMatchObject({ month: "2026-11", hasData: true, daysWorked: 10.5, workingDays: 20, avgHours: 8.2, present: 0 });
  });
  it("takes the first payslip", () => {
    expect(parseLatestPayslip({ payslips: [] })).toBeNull();
    expect(parseLatestPayslip({ payslips: [{ id: "1", month: "2026-10", net: 5000, gross: 6000, currency: "INR" }] })?.net).toBe(5000);
  });
  it("prefers next holiday, falls back to list", () => {
    expect(parseNextHoliday({ next: { date: "2026-12-25", name: "Christmas", weekday: "Friday" } })?.name).toBe("Christmas");
    expect(parseNextHoliday({ next: null, holidays: [{ date: "2026-12-26", name: "B" }] })?.name).toBe("B");
    expect(parseNextHoliday({ next: null, holidays: [] })).toBeNull();
  });
  it("parses career gaps and only keeps http(s) course urls", () => {
    const c = parseCareer({
      has_data: true,
      current_level: { title: "SE" },
      target_level: { title: "Senior SE" },
      skills_gap: [{ skill: "Go", required: 4, current: 2, gap: 2 }],
      suggested_courses: [{ id: "c", title: "Go 101", skill: "Go", url: "javascript:alert(1)" }],
    });
    expect(c?.gaps[0].required).toBe(4);
    expect(c?.courses[0].url).toBeNull();
  });
});
