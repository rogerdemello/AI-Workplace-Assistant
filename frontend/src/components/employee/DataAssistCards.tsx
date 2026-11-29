import { useEffect, useState, type ReactNode } from "react";
import { CalendarCheck, CalendarDays, GraduationCap, Wallet } from "lucide-react";
import {
  formatMoney,
  getAttendanceSummary,
  getCareer,
  getLatestPayslip,
  getNextHoliday,
  type AttendanceSummary,
  type CareerBrief,
  type HolidayBrief,
  type PayslipBrief,
} from "@/lib/api/data-assist";

interface Slot<T> {
  loaded: boolean;
  value: T | null;
}
function emptySlot<T>(): Slot<T> {
  return { loaded: false, value: null };
}

function Card({ icon, title, children }: { icon: ReactNode; title: string; children: ReactNode }) {
  return (
    <div className="rounded-2xl border border-border bg-card p-5">
      <div className="flex items-center gap-2 text-xs uppercase tracking-[0.16em] text-muted-foreground">
        {icon}
        {title}
      </div>
      <div className="mt-3">{children}</div>
    </div>
  );
}
const Empty = ({ children }: { children: ReactNode }) => <p className="text-sm text-muted-foreground">{children}</p>;

function monthLabel(ym: string): string {
  const d = new Date(`${ym}-01T00:00:00`);
  return Number.isNaN(d.getTime()) ? ym : d.toLocaleDateString(undefined, { month: "long", year: "numeric" });
}

export function DataAssistCards() {
  const [att, setAtt] = useState<Slot<AttendanceSummary>>(emptySlot());
  const [pay, setPay] = useState<Slot<PayslipBrief>>(emptySlot());
  const [hol, setHol] = useState<Slot<HolidayBrief>>(emptySlot());
  const [car, setCar] = useState<Slot<CareerBrief>>(emptySlot());

  useEffect(() => {
    void getAttendanceSummary().then((value) => setAtt({ loaded: true, value }));
    void getLatestPayslip().then((value) => setPay({ loaded: true, value }));
    void getNextHoliday().then((value) => setHol({ loaded: true, value }));
    void getCareer().then((value) => setCar({ loaded: true, value }));
  }, []);

  const firstCourse = car.value?.courses[0];

  return (
    <section className="mt-10" aria-label="Data assist">
      <div className="text-xs uppercase tracking-[0.18em] text-muted-foreground mb-3">Data assist</div>
      <div className="grid md:grid-cols-2 xl:grid-cols-4 gap-4">
        <Card icon={<CalendarCheck className="size-3.5" />} title="Attendance">
          {!att.loaded ? (
            <Empty>Loading…</Empty>
          ) : att.value?.hasData ? (
            <>
              <div className="font-display text-3xl tracking-tight">
                {att.value.daysWorked}
                <span className="text-base text-muted-foreground"> / {att.value.workingDays} days</span>
              </div>
              <div className="text-xs text-muted-foreground mt-1">
                {monthLabel(att.value.month)} · {att.value.wfh} WFH · {att.value.leave} leave · {att.value.absent} absent
                {att.value.avgHours != null && ` · avg ${att.value.avgHours}h`}
              </div>
            </>
          ) : (
            <Empty>No attendance recorded for this month yet.</Empty>
          )}
        </Card>

        <Card icon={<Wallet className="size-3.5" />} title="Latest payslip">
          {!pay.loaded ? (
            <Empty>Loading…</Empty>
          ) : pay.value ? (
            <>
              <div className="font-display text-3xl tracking-tight">{formatMoney(pay.value.net, pay.value.currency)}</div>
              <div className="text-xs text-muted-foreground mt-1">Net pay · {monthLabel(pay.value.month)}</div>
            </>
          ) : (
            <Empty>No payslip has been published for you yet.</Empty>
          )}
        </Card>

        <Card icon={<CalendarDays className="size-3.5" />} title="Next holiday">
          {!hol.loaded ? (
            <Empty>Loading…</Empty>
          ) : hol.value ? (
            <>
              <div className="font-medium">
                {hol.value.name}
                {hol.value.optional && <span className="ml-2 text-[11px] text-muted-foreground">optional</span>}
              </div>
              <div className="text-xs text-muted-foreground mt-1">
                {new Date(`${hol.value.date}T00:00:00`).toLocaleDateString(undefined, { day: "numeric", month: "long" })} ·{" "}
                {hol.value.weekday}
              </div>
            </>
          ) : (
            <Empty>No upcoming holidays on the calendar.</Empty>
          )}
        </Card>

        <Card icon={<GraduationCap className="size-3.5" />} title="Grow your career">
          {!car.loaded ? (
            <Empty>Loading…</Empty>
          ) : car.value?.hasData && car.value.targetTitle ? (
            <div className="space-y-2">
              <div className="text-sm">
                Next step: <span className="font-medium">{car.value.targetTitle}</span>
              </div>
              {car.value.gaps.length === 0 ? (
                <Empty>You meet every listed skill for this role.</Empty>
              ) : (
                <ul className="text-xs text-muted-foreground space-y-0.5">
                  {car.value.gaps.slice(0, 3).map((g) => (
                    <li key={g.skill}>
                      {g.skill}: level {g.current} of {g.required}
                    </li>
                  ))}
                </ul>
              )}
              {firstCourse &&
                (firstCourse.url ? (
                  <a href={firstCourse.url} target="_blank" rel="noreferrer" className="text-xs text-accent hover:underline">
                    Course: {firstCourse.title}
                  </a>
                ) : (
                  <div className="text-xs text-accent">Course: {firstCourse.title}</div>
                ))}
            </div>
          ) : (
            <Empty>Career paths have not been set up yet. Ask HR, or tell MARK your skills.</Empty>
          )}
        </Card>
      </div>
    </section>
  );
}
