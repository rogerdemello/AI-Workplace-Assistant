import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { createRoom, listRooms, parseFacilities, updateRoom, type Room } from "@/lib/api/rooms";

interface Props {
  open: boolean;
  onClose: () => void;
  onChanged: () => void;
}

interface FormState {
  id: string | null;
  name: string;
  capacity: string;
  location: string;
  facilities: string;
}
const BLANK: FormState = { id: null, name: "", capacity: "8", location: "", facilities: "" };

export function RoomsAdminDialog({ open, onClose, onChanged }: Props) {
  const [rooms, setRooms] = useState<Room[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [form, setForm] = useState<FormState>(BLANK);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    void listRooms(true).then((rows) => {
      setRooms(rows);
      setLoaded(true);
    });
  }, []);

  useEffect(() => {
    if (open) {
      setForm(BLANK);
      load();
    }
  }, [open, load]);

  const save = async () => {
    const capacity = Number(form.capacity);
    if (!form.name.trim()) return toast.error("Room name is required.");
    if (!Number.isInteger(capacity) || capacity < 1 || capacity > 10000) return toast.error("Capacity must be a whole number of 1 or more.");
    setBusy(true);
    const payload = {
      name: form.name.trim(),
      capacity,
      location: form.location.trim() || null,
      facilities: parseFacilities(form.facilities),
    };
    const res = form.id ? await updateRoom(form.id, payload) : await createRoom(payload);
    setBusy(false);
    if (!res.ok) return toast.error(res.error || "Could not save the room.");
    toast.success(form.id ? "Room updated." : "Room added.");
    setForm(BLANK);
    load();
    onChanged();
  };

  const setActive = async (room: Room, active: boolean) => {
    if (!active && !window.confirm(`Deactivate "${room.name}"? It disappears from booking; existing bookings stay.`)) return;
    const res = await updateRoom(room.id, { is_active: active });
    if (!res.ok) return toast.error(res.error || "Could not update the room.");
    toast.success(active ? "Room reactivated." : "Room deactivated.");
    load();
    onChanged();
  };

  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-2xl max-h-[88vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>Manage rooms</DialogTitle>
          <DialogDescription>Add, edit, or deactivate bookable meeting rooms.</DialogDescription>
        </DialogHeader>

        <div className="rounded-xl border border-border p-4 space-y-3">
          <div className="text-sm font-medium">{form.id ? "Edit room" : "Add a room"}</div>
          <div className="grid sm:grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <Label htmlFor="room-name">Name</Label>
              <Input id="room-name" value={form.name} maxLength={100} onChange={(e) => setForm({ ...form, name: e.target.value })} />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="room-cap">Capacity</Label>
              <Input id="room-cap" type="number" min={1} value={form.capacity} onChange={(e) => setForm({ ...form, capacity: e.target.value })} />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="room-loc">Location</Label>
              <Input id="room-loc" value={form.location} maxLength={100} placeholder="Floor 2, East wing" onChange={(e) => setForm({ ...form, location: e.target.value })} />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="room-fac">Facilities (comma separated)</Label>
              <Input id="room-fac" value={form.facilities} placeholder="projector, whiteboard" onChange={(e) => setForm({ ...form, facilities: e.target.value })} />
            </div>
          </div>
          <div className="flex gap-2">
            <Button onClick={() => void save()} disabled={busy}>{busy ? "Saving…" : form.id ? "Save changes" : "Add room"}</Button>
            {form.id && <Button variant="ghost" onClick={() => setForm(BLANK)}>Cancel edit</Button>}
          </div>
        </div>

        <div className="space-y-2">
          {!loaded && <div className="text-sm text-muted-foreground">Loading…</div>}
          {loaded && rooms.length === 0 && (
            <div className="text-sm text-muted-foreground text-center py-4">No rooms yet. Add your first room above.</div>
          )}
          {rooms.map((r) => (
            <div key={r.id} className="flex items-center justify-between gap-3 rounded-xl border border-border p-3" data-testid="admin-room">
              <div className="min-w-0">
                <div className="text-sm font-medium flex items-center gap-2">
                  {r.name}
                  {!r.is_active && <span className="text-[11px] px-1.5 py-0.5 rounded bg-secondary text-muted-foreground">inactive</span>}
                </div>
                <div className="text-xs text-muted-foreground truncate">
                  {r.capacity} seats{r.location ? ` · ${r.location}` : ""}{r.facilities.length ? ` · ${r.facilities.join(", ")}` : ""}
                </div>
              </div>
              <div className="flex gap-2 shrink-0 text-xs">
                <button
                  type="button"
                  className="px-2.5 py-1 rounded-md border border-border hover:bg-secondary"
                  onClick={() => setForm({ id: r.id, name: r.name, capacity: String(r.capacity), location: r.location ?? "", facilities: r.facilities.join(", ") })}
                >
                  Edit
                </button>
                <button type="button" className="px-2.5 py-1 rounded-md border border-border hover:bg-secondary" onClick={() => void setActive(r, !r.is_active)}>
                  {r.is_active ? "Deactivate" : "Reactivate"}
                </button>
              </div>
            </div>
          ))}
        </div>
      </DialogContent>
    </Dialog>
  );
}
