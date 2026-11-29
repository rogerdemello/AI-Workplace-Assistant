import { ensureSessionToken } from "@/lib/chat-api";
import { parseServerDate } from "@/lib/utils";
import { apiBaseUrl, extractErrorMessage, getJson, readStoredSession } from "@/lib/api/client";

export interface Room {
  id: string;
  name: string;
  capacity: number;
  location: string | null;
  facilities: string[];
  is_active: boolean;
  created_at: string;
}

export interface TimeSlot {
  start: string;
  end: string;
  available: boolean;
}

export interface AvailabilityResponse {
  room_id: string;
  date: string;
  available: boolean;
  slots: TimeSlot[];
}

export interface RoomBooking {
  id: string;
  room_id: string;
  user_id: string;
  title: string;
  start_time: string;
  end_time: string;
  created_at: string;
}

export interface RoomBookingCreate {
  room_id: string;
  title: string;
  start_time: string;
  end_time: string;
}

export async function listRooms(includeInactive = false): Promise<Room[]> {
  const rows = await getJson<Room[]>(`/api/v1/rooms${includeInactive ? "?include_inactive=true" : ""}`);
  return Array.isArray(rows) ? rows : [];
}

export async function getRoomAvailability(
  roomId: string,
  date: string,
): Promise<AvailabilityResponse | null> {
  return getJson<AvailabilityResponse>(
    `/api/v1/rooms/${roomId}/availability?date=${encodeURIComponent(date)}`,
  );
}

export async function getMyBookings(): Promise<RoomBooking[]> {
  const rows = await getJson<RoomBooking[]>("/api/v1/rooms/bookings/my");
  return Array.isArray(rows) ? rows : [];
}

export async function bookRoom(
  body: RoomBookingCreate,
): Promise<{ ok: boolean; data?: RoomBooking; error?: string }> {
  const token = await ensureSessionToken(readStoredSession());
  if (!token) return { ok: false, error: "Not authenticated" };
  try {
    const response = await fetch(`${apiBaseUrl()}/api/v1/rooms/book`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify(body),
    });
    if (!response.ok) {
      const msg = await extractErrorMessage(response);
      return { ok: false, error: msg };
    }
    return { ok: true, data: (await response.json()) as RoomBooking };
  } catch {
    return { ok: false, error: "Network error" };
  }
}

export async function cancelBooking(bookingId: string): Promise<boolean> {
  const token = await ensureSessionToken(readStoredSession());
  if (!token) return false;
  try {
    const response = await fetch(`${apiBaseUrl()}/api/v1/rooms/bookings/${bookingId}`, {
      method: "DELETE",
      headers: { Authorization: `Bearer ${token}` },
    });
    return response.ok;
  } catch {
    return false;
  }
}

export interface RoomInput {
  name: string;
  capacity: number;
  location?: string | null;
  facilities: string[];
}

async function roomWrite(
  method: "POST" | "PATCH",
  path: string,
  body: Record<string, unknown>,
): Promise<{ ok: boolean; data?: Room; error?: string }> {
  const token = await ensureSessionToken(readStoredSession());
  if (!token) return { ok: false, error: "Not authenticated" };
  try {
    const response = await fetch(`${apiBaseUrl()}${path}`, {
      method,
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!response.ok) return { ok: false, error: await extractErrorMessage(response) };
    return { ok: true, data: (await response.json()) as Room };
  } catch {
    return { ok: false, error: "Network error" };
  }
}

export function createRoom(input: RoomInput) {
  return roomWrite("POST", "/api/v1/rooms", { ...input, location: input.location || null });
}

export function updateRoom(id: string, input: Partial<RoomInput> & { is_active?: boolean }) {
  return roomWrite("PATCH", `/api/v1/rooms/${id}`, input);
}

/** Splits "projector, whiteboard" into trimmed, de-duplicated facility names. */
export function parseFacilities(raw: string): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const part of raw.split(",")) {
    const t = part.trim();
    if (t && !seen.has(t.toLowerCase())) {
      seen.add(t.toLowerCase());
      out.push(t);
    }
  }
  return out;
}

/** Bookings that have not started yet, soonest first. */
export function upcomingBookings(bookings: RoomBooking[], now: Date = new Date()): RoomBooking[] {
  const cutoff = now.getTime();
  return bookings
    .filter((b) => parseServerDate(b.start_time).getTime() >= cutoff)
    .sort((a, b) => parseServerDate(a.start_time).getTime() - parseServerDate(b.start_time).getTime());
}
