import { describe, expect, it } from "vitest";
import { parseFacilities, upcomingBookings, type RoomBooking } from "./rooms";

const b = (id: string, start: string): RoomBooking => ({
  id, room_id: "r", user_id: "u", title: id, start_time: start, end_time: start, created_at: start,
});

describe("rooms helpers", () => {
  it("parses facilities, trimming and de-duplicating", () => {
    expect(parseFacilities(" projector, Whiteboard ,,projector")).toEqual(["projector", "Whiteboard"]);
    expect(parseFacilities("")).toEqual([]);
  });
  it("keeps only upcoming bookings, soonest first (naive timestamps are UTC)", () => {
    const now = new Date("2026-11-28T10:00:00Z");
    const out = upcomingBookings([b("past", "2026-11-27T09:00:00"), b("later", "2026-12-01T09:00:00"), b("soon", "2026-11-28T11:00:00")], now);
    expect(out.map((x) => x.id)).toEqual(["soon", "later"]);
  });
});
