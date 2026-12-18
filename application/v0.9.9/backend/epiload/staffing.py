"""Staff identities, nurse roster, on-call rota, schedule requests and education days.

Identities are generated (names, employee numbers, licences, contact details are fictional) and stored in the
staff table, so every later change made through the application is persisted and reflected everywhere the name
is shown. Roster codes: D = day 07:00-19:00, N = night 19:00-07:00, OFF, AL = annual leave, EDU = education day.
"""
import calendar
import random
import re
from datetime import date, timedelta
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from .db import utcnow, today
from .security import fail
from .tables import Staff, Department, ShiftAssignment, OnCall, ScheduleRequest, EducationBooking, Account, Hospital
from .inventory import audit, setting, touch

CODES = ("D", "N", "OFF", "AL", "EDU")
CYCLE = ["D", "D", "N", "N", "OFF", "OFF", "OFF"]  # pattern for a nurse who joins mid-month
EDU_TOPICS = ["BLS recertification", "ACLS provider course", "Infection prevention & control update", "Medication safety",
              "Ventilator management workshop", "Sepsis recognition & bundle", "Early warning score (NEWS2) training",
              "Pressure injury prevention", "Blood transfusion safety", "Wound care", "Preceptorship programme"]

NAMES = {
    "Saudi": {"F": ["Noura", "Sara", "Reem", "Haya", "Lama", "Hessa", "Amal", "Maha", "Nouf", "Asma", "Shahad", "Ruba", "Joud", "Layla",
                    "Hind", "Mashael", "Wafa", "Ghadah", "Arwa", "Bayan", "Areej", "Lujain", "Rawan", "Afnan", "Raghad", "Abrar"],
              "M": ["Mohammed", "Abdullah", "Ahmed", "Khalid", "Faisal", "Omar", "Fahad", "Sultan", "Turki", "Nasser", "Yousef", "Hassan",
                    "Majed", "Bandar", "Hamad", "Abdulrahman", "Abdulaziz", "Waleed", "Ziyad", "Rakan", "Nawaf", "Talal"],
              "L": ["Al-Harbi", "Al-Ghamdi", "Al-Zahrani", "Al-Otaibi", "Al-Qahtani", "Al-Shehri", "Al-Malki", "Al-Mutairi", "Al-Dosari",
                    "Al-Shammari", "Al-Juhani", "Al-Subaie", "Al-Amri", "Al-Asmari", "Al-Sulami", "Al-Anazi", "Al-Faifi", "Hakami",
                    "Al-Hazmi", "Al-Thaqafi", "Al-Maliki", "Al-Rashidi", "Al-Saadi", "Al-Baqami", "Al-Shareef", "Bawazir", "Al-Jedaani"]},
    "Filipino": {"F": ["Maria", "Kristine", "Jennifer", "Mary Grace", "Rachelle", "Joanna", "Liza", "Angelica", "Camille", "Rowena",
                       "Jasmine", "Charmaine", "Mae", "Rhea", "Aileen", "Joy", "Katherine", "Shiela"],
                 "M": ["John Paul", "Mark", "Christian", "Jerome", "Ryan", "Joel", "Rommel", "Jayson", "Carlo"],
                 "L": ["Santos", "Reyes", "Cruz", "Bautista", "Garcia", "Mendoza", "Villanueva", "Dela Cruz", "Ramos", "Aquino", "Castillo",
                       "Navarro", "Flores", "Gonzales", "Pascual", "Domingo", "Manalo", "Soriano"]},
    "Indian": {"F": ["Anju", "Sneha", "Divya", "Reshma", "Neethu", "Jincy", "Priya", "Lekha", "Soumya", "Bincy", "Aswathy", "Merin", "Shilpa"],
               "M": ["Jibin", "Arun", "Vishnu", "Abhilash", "Rahul", "Nikhil", "Sanjay"],
               "L": ["Thomas", "Joseph", "Mathew", "Varghese", "Nair", "Pillai", "Kurian", "George", "Menon", "Abraham", "Philip", "Jacob"]},
    "Malaysian": {"F": ["Nurul Huda", "Farah Izzati", "Aina Sofea", "Nur Aisyah", "Siti Aminah"], "M": ["Muhammad Hafiz", "Amirul"],
                  "L": ["Ismail", "Rahman", "Hassan", "Yusof", "Othman", "Abdullah"]},
    "Jordanian": {"F": ["Rania", "Dana", "Lina", "Rasha", "Tala", "Sawsan"], "M": ["Ahmad", "Yazan", "Laith", "Mohannad"],
                  "L": ["Haddad", "Khalil", "Odeh", "Al-Zoubi", "Al-Masri", "Hijazi"]},
    "Egyptian": {"F": ["Mariam", "Yasmin", "Heba", "Dina", "Nermeen", "Rehab"], "M": ["Mahmoud", "Mostafa", "Karim", "Tarek", "Amr", "Hany"],
                 "L": ["Abdelrahman", "Farouk", "Mansour", "Shaker", "Fathy", "Saeed", "Ibrahim"]},
    "Pakistani": {"F": ["Ayesha", "Sana", "Hira", "Mahnoor"], "M": ["Usman", "Bilal", "Imran", "Asad", "Hamza"],
                  "L": ["Khan", "Siddiqui", "Qureshi", "Malik", "Chaudhry"]},
    "Sudanese": {"F": ["Amna", "Hiba", "Tasneem"], "M": ["Osman", "Elfatih", "Abubakr", "Hisham", "Mohamed"],
                 "L": ["Elhassan", "Abdalla", "Elamin", "Babiker", "Osman"]},
}
NURSE_MIX = [("Saudi", 40), ("Filipino", 27), ("Indian", 17), ("Malaysian", 5), ("Jordanian", 4), ("Egyptian", 4), ("Pakistani", 3)]
PHYSICIAN_MIX = [("Saudi", 55), ("Egyptian", 14), ("Sudanese", 10), ("Pakistani", 9), ("Jordanian", 7), ("Indian", 5)]


def email_domain(short: str) -> str:
    return re.sub(r"[^a-z0-9]", "", short.lower()) + ".epiload.local"


def _slug(x: str) -> str:
    return re.sub(r"[^a-z]", "", x.lower().replace("al-", "al"))


class IdentityFactory:
    """Generates unique, plausible staff identities for one hospital."""

    def __init__(self, rng: random.Random, hospital_id: str, short: str):
        self.rng, self.hid, self.domain = rng, hospital_id, email_domain(short)
        self.names: set[str] = set()
        self.emails: set[str] = set()
        self.counter = 10000

    def make(self, role: str, kind: str, idx: int, position: str | None = None) -> dict:
        r, t = self.rng, today()
        mix = NURSE_MIX if role == "nurse" else PHYSICIAN_MIX
        nat = r.choices([m[0] for m in mix], [m[1] for m in mix])[0]
        female = r.random() < (0.82 if role == "nurse" else 0.38)
        pool = NAMES[nat]
        for _ in range(50):
            first, last = r.choice(pool["F" if female else "M"]), r.choice(pool["L"])
            if f"{first} {last}" not in self.names:
                break
        name = f"{first} {last}"
        self.names.add(name)
        local = f"{_slug(first)}.{_slug(last)}"
        email, n = f"{local}@{self.domain}", 2
        while email in self.emails:
            email, n = f"{local}{n}@{self.domain}", n + 1
        self.emails.add(email)
        self.counter += r.randint(1, 37)
        years = r.triangular(0.3, 20, 3) if role == "nurse" else r.triangular(1, 25, 6)
        hire = t - timedelta(days=int(years * 365))
        if role == "nurse":
            position = position or ("charge_nurse" if idx % 9 == 1 else "staff_nurse")
            if position in ("head_nurse", "director_of_nursing"):
                years = max(years, r.uniform(12, 24)); hire = t - timedelta(days=int(years * 365))
            unit = "ICU" if kind == "icu" else "Medical Ward"
            title = {"charge_nurse": "Charge Nurse", "head_nurse": f"Head Nurse, {unit}", "director_of_nursing": "Director of Nursing"}.get(position) \
                or ("Senior Staff Nurse" if years >= 9 else "Staff Nurse II" if years >= 3 else "Staff Nurse I")
            if kind == "icu" and position == "staff_nurse" and r.random() < 0.25:
                title = "Critical Care Nurse Specialist"
            certs = ["BLS"] + (["ACLS"] if kind == "icu" or position != "staff_nurse" or r.random() < 0.45 else []) \
                + (["CCRN"] if kind == "icu" and r.random() < 0.2 else []) + (["Nursing Leadership"] if position in ("head_nurse", "director_of_nursing") else [])
        else:
            position = position or ("consultant" if idx == 0 else r.choice(["specialist", "specialist", "resident"]))
            spec = "Intensivist" if kind == "icu" else "Internal Medicine"
            title = {"consultant": f"Consultant, {spec}", "specialist": f"Specialist, {spec}", "resident": f"Resident, {spec}"}[position]
            certs = ["BLS", "ACLS"] + (["ATLS"] if r.random() < 0.3 else [])
            name = f"Dr. {name}"
        return {"display_name": name, "gender": "Female" if female else "Male", "nationality": nat, "job_title": title, "position": position,
                "employee_no": f"{self.hid[3:]}{self.counter:05d}", "email": email,
                "phone": f"+966 5{r.randint(0, 9)} {r.randint(100, 999)} {r.randint(1000, 9999)}",
                "license_no": f"SCFHS-{r.randint(10_000_000, 99_999_999)}",
                "license_expiry": t + timedelta(days=r.randint(20, 900)), "hire_date": hire, "certifications": certs}


# ---------------------------------------------------------------- months & roster
def month_bounds(month: str | None) -> tuple[date, date]:
    if month:
        if not re.fullmatch(r"\d{4}-\d{2}", month):
            fail(422, "month must be YYYY-MM")
        y, m = map(int, month.split("-"))
        if not 1 <= m <= 12:
            fail(422, "month must be YYYY-MM")
    else:
        t = today(); y, m = t.year, t.month
    return date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])


def next_month_start(d: date) -> date:
    return (d.replace(day=28) + timedelta(days=4)).replace(day=1)


def roster_horizon() -> tuple[date, date]:
    """Published roster window: the current and the next calendar month."""
    start = today().replace(day=1)
    nxt = next_month_start(start)
    return start, nxt.replace(day=calendar.monthrange(nxt.year, nxt.month)[1])


SHIFTS_PER_MONTH = 16   # 16 x 12 h = 192 h per month (about 44 h per week)
MAX_CONSECUTIVE = 3


def current_shift(now=None) -> tuple[date, str]:
    """(roster day, code) of the shift running now: D 07:00-19:00, N 19:00-07:00 (a night belongs to the day it starts)."""
    from datetime import datetime as _dt
    from . import config
    n = (now or _dt.now(config.TIMEZONE)).astimezone(config.TIMEZONE)
    if 7 <= n.hour < 19:
        return n.date(), "D"
    return (n.date() if n.hour >= 19 else n.date() - timedelta(days=1)), "N"


def _month_spans(start: date, end: date):
    a = start
    while a <= end:
        b = min(end, month_bounds(a.strftime("%Y-%m"))[1])
        yield a, b
        a = b + timedelta(days=1)


def build_roster(s: Session, d: Department, nurses: list[Staff], rng: random.Random, start: date, end: date):
    """Balanced 12-hour roster: each nurse is planned for up to 16 shifts a month; every shift is filled up to the unit's
    planned nurses-per-shift; no day shift straight after a night, at most 3 shifts in a row; some planned annual leave.
    Days the plan cannot be met are left short on purpose so the roster shows the staffing gap."""
    target = d.nurses_per_shift or max(1, round(len(nurses) / 4))
    t = today()
    prev: dict[int, list[str]] = {}
    for n in nurses:  # last 3 rostered codes before `start`, for rest rules across months
        prev[n.id] = list(reversed(s.execute(select(ShiftAssignment.code).where(ShiftAssignment.staff_id == n.id, ShiftAssignment.day < start)
                                             .order_by(ShiftAssignment.day.desc()).limit(3)).scalars().all()))
    for a, b in _month_spans(start, end):
        days = [a + timedelta(days=k) for k in range((b - a).days + 1)]
        leave: dict[int, set[date]] = {}
        for n in nurses:
            if rng.random() < 0.09:
                l0 = a + timedelta(days=rng.randint(0, max(0, len(days) - 8)))
                if a <= t <= b and l0 <= t:  # never put someone on leave mid-way into the current week
                    l0 = max(l0, t + timedelta(days=2))
                leave[n.id] = {l0 + timedelta(days=k) for k in range(rng.randint(5, 10)) if l0 + timedelta(days=k) <= b}
        count = {n.id: 0 for n in nurses}
        hist = {n.id: list(prev.get(n.id, [])) for n in nurses}
        plan: dict[tuple[int, date], str] = {}
        for di, day in enumerate(days):
            taken: set[int] = set()
            for code in ("D", "N"):
                def ok(n, strict=True):
                    if n.id in taken or day in leave.get(n.id, ()):
                        return False
                    h = hist[n.id]
                    if code == "D" and h and h[-1] == "N":
                        return False
                    if strict and (count[n.id] >= SHIFTS_PER_MONTH or (len(h) >= MAX_CONSECUTIVE and all(x in ("D", "N") for x in h[-MAX_CONSECUTIVE:]))):
                        return False
                    return True
                cand = [n for n in nurses if ok(n)]
                left = len(days) - di
                cand.sort(key=lambda n: (-(SHIFTS_PER_MONTH - count[n.id]) / left, 0 if hist[n.id][-1:] == [code] else 1, rng.random()))
                charge = next((n for n in cand if n.position == "charge_nurse"), None)
                if charge is not None:  # every shift is led by a charge nurse
                    cand.remove(charge); cand.insert(0, charge)
                pick = cand[:target]
                if day == t and len(pick) < target:  # today's shifts are always fully staffed at go-live
                    pick += [n for n in nurses if ok(n, strict=False) and n not in pick][: target - len(pick)]
                for n in pick:
                    plan[(n.id, day)] = code; taken.add(n.id); count[n.id] += 1
            for n in nurses:
                c = plan.get((n.id, day)) or ("AL" if day in leave.get(n.id, ()) else "OFF")
                hist[n.id].append(c)
                s.add(ShiftAssignment(staff_id=n.id, day=day, department_id=d.id, code=c, updated_by="roster"))
        prev = {k: v[-3:] for k, v in hist.items()}


def seed_duty_board(s: Session, d: Department, nurses: list[Staff]):
    """At go-live the nurses rostered on the current shift are on duty; the first nurse of each unit (the demo
    nurse account) is placed on the current shift so the account opens with patients."""
    day, code = current_shift()
    rows = {r.staff_id: r for r in s.execute(select(ShiftAssignment).where(ShiftAssignment.department_id == d.id, ShiftAssignment.day == day)).scalars()}
    first = nurses[0]
    if first.id in rows and rows[first.id].code != code:
        prior = {r.staff_id:r for r in s.scalars(select(ShiftAssignment).where(ShiftAssignment.department_id==d.id,ShiftAssignment.day==day-timedelta(days=1)))}
        following = {r.staff_id:r for r in s.scalars(select(ShiftAssignment).where(ShiftAssignment.department_id==d.id,ShiftAssignment.day==day+timedelta(days=1)))}
        def safe(sid,c):
            return not (c=="D" and sid in prior and prior[sid].code=="N" or c=="N" and sid in following and following[sid].code=="D")
        eligible=[r for sid,r in rows.items() if r.code==code and sid!=first.id]
        other=next((r for r in eligible if safe(first.id,code) and safe(r.staff_id,rows[first.id].code)),None)
        if not other and eligible: other=eligible[0]
        if other:
            rows[first.id].code, other.code = other.code, rows[first.id].code
            # Synthetic go-live may require a demo nurse on duty. Prefer a safe swap;
            # otherwise show an adjacent staffing gap instead of an unsafe N->D pair.
            for sid in (first.id,other.staff_id):
                if rows[sid].code=="D" and sid in prior and prior[sid].code=="N": prior[sid].code="OFF"
                if rows[sid].code=="N" and sid in following and following[sid].code=="D": following[sid].code="OFF"
    for n in nurses:
        n.on_shift = n.id in rows and rows[n.id].code == code


def sync_on_shift(s: Session, now=None) -> int:
    """The live duty board follows the roster: nurses rostered on the shift running now are on shift."""
    day, code = current_shift(now)
    changed = 0
    for d in s.execute(select(Department)).scalars().all():
        on = set(s.execute(select(ShiftAssignment.staff_id).where(ShiftAssignment.department_id == d.id, ShiftAssignment.day == day,
                                                                 ShiftAssignment.code == code)).scalars())
        if not on:
            continue  # no roster for this unit (yet): leave the manual duty board alone
        moved = False
        for n in bedside_nurses(s, d):
            want = n.id in on
            if n.on_shift != want:
                n.on_shift, moved = want, True; changed += 1
        for doc in physicians(s, d):  # physicians' duty status follows their rota too
            doc.on_shift = doc.id in set(s.execute(select(ShiftAssignment.staff_id).where(ShiftAssignment.staff_id == doc.id, ShiftAssignment.day == day,
                                                                                         ShiftAssignment.code == code)).scalars())
        if moved:
            touch(s, d.hospital_id, d.kind)
            from . import assignments
            assignments.reassign_after_shift_change(s, d)
    return changed


def build_oncall(s: Session, d: Department, start: date, end: date):
    """Primary and backup on-call nurse per day, drawn in rotation from nurses who are OFF that day."""
    rows = s.execute(select(ShiftAssignment.day, ShiftAssignment.staff_id).join(Staff, Staff.id == ShiftAssignment.staff_id).where(
        Staff.role == "nurse", ShiftAssignment.department_id == d.id, ShiftAssignment.code == "OFF", ShiftAssignment.day.between(start, end))
        .order_by(ShiftAssignment.day, ShiftAssignment.staff_id)).all()
    by_day: dict[date, list[int]] = {}
    for day, sid in rows:
        by_day.setdefault(day, []).append(sid)
    count: dict[int, int] = {}
    for day in sorted(by_day):
        pool = sorted(by_day[day], key=lambda x: (count.get(x, 0), (x * 7919 + day.toordinal()) % 101))
        for kind, sid in zip(("primary", "backup"), pool[:2]):
            s.add(OnCall(department_id=d.id, day=day, kind=kind, staff_id=sid))
            count[sid] = count.get(sid, 0) + 1


def ensure_roster(s: Session, d: Department):
    """Publish the roster for any day of the horizon (this month and next) that has none, e.g. when a new month starts."""
    start, end = roster_horizon()
    nurses = bedside_nurses(s, d)
    last = s.execute(select(func.max(ShiftAssignment.day)).where(ShiftAssignment.staff_id.in_([n.id for n in nurses] or [-1]))).scalar()
    if last is not None and last >= end:
        return
    begin = (last + timedelta(days=1)) if last else start
    if d.nurses_per_shift is None:
        d.nurses_per_shift = max(1, sum(1 for n in nurses if n.on_shift) or round(len(nurses) / 4))
    build_roster(s, d, nurses, random.Random(d.id * 1000 + begin.toordinal()), begin, end)
    s.flush()
    build_oncall(s, d, begin, end)


# ---------------------------------------------------------------- views
def staff_brief(x: Staff) -> dict:
    return {"id": x.id, "name": x.display_name, "job_title": x.job_title, "employee_no": x.employee_no}


def bedside_nurses(s: Session, d: Department) -> list[Staff]:
    """Nurses who work rostered 12-hour shifts on the unit (head nurses and the director of nursing are not on the shift roster)."""
    return s.execute(select(Staff).where(Staff.department_id == d.id, Staff.role == "nurse", Staff.active.is_(True),
                                         (Staff.position.is_(None)) | Staff.position.in_(("staff_nurse", "charge_nurse"))).order_by(Staff.code)).scalars().all()


def roster_grid(s: Session, d: Department, start: date, end: date) -> dict:
    nurses = sorted(bedside_nurses(s, d), key=lambda n: (n.position != "charge_nurse", n.display_name))
    cells = s.execute(select(ShiftAssignment).where(ShiftAssignment.department_id == d.id, ShiftAssignment.day.between(start, end))).scalars().all()
    by = {}
    for c in cells:
        by.setdefault(c.staff_id, {})[c.day.isoformat()] = c.code
    days = [(start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)]
    from .inventory import dept_state
    st = dept_state(s, d)
    plan = d.nurses_per_shift or 0
    safe = -(-st["occupied"] // d.beds_per_nurse) if d.beds_per_nurse else 0  # nurses needed for today's patients at the ratio
    cov = {}
    for x in days:
        c = {k: sum(1 for n in nurses if by.get(n.id, {}).get(x) == k) for k in ("D", "N", "AL", "EDU")}
        low = min(c["D"], c["N"])
        c["status"] = "unsafe" if low < safe else "below_plan" if low < plan else "ok"
        cov[x] = c
    rows = []
    for n in nurses:
        codes = [by.get(n.id, {}).get(x) for x in days]
        rows.append({**staff_brief(n), "codes": codes, "shifts": sum(1 for c in codes if c in ("D", "N")),
                     "nights": sum(1 for c in codes if c == "N"), "leave": sum(1 for c in codes if c == "AL")})
    return {"department": d.kind, "start": start.isoformat(), "end": end.isoformat(), "days": days, "staff": rows, "coverage": cov,
            "plan_per_shift": plan, "safe_minimum": safe, "beds_per_nurse": d.beds_per_nurse, "occupied": st["occupied"],
            "shifts_per_month": SHIFTS_PER_MONTH}


def oncall_list(s: Session, d: Department, start: date, end: date) -> list[dict]:
    rows = s.execute(select(OnCall, Staff).join(Staff, Staff.id == OnCall.staff_id).where(
        OnCall.department_id == d.id, OnCall.day.between(start, end)).order_by(OnCall.day, OnCall.kind.desc())).all()
    return [{"day": o.day.isoformat(), "kind": o.kind, "staff_id": x.id, "name": x.display_name, "phone": x.phone} for o, x in rows]


def request_dict(s: Session, r: ScheduleRequest) -> dict:
    who = s.get(Staff, r.staff_id)
    other = s.get(Staff, r.swap_with_staff_id) if r.swap_with_staff_id else None
    dept = s.get(Department, who.department_id) if who and who.department_id else None
    return {"id": r.id, "kind": r.kind, "status": r.status, "start_day": r.start_day.isoformat(), "end_day": r.end_day.isoformat(),
            "requested_code": r.requested_code, "note": r.note, "staff": staff_brief(who), "department": dept.kind if dept else None,
            "swap_with": staff_brief(other) if other else None, "created_at": r.created_at.isoformat(),
            "decided_by": r.decided_by, "decided_at": r.decided_at.isoformat() if r.decided_at else None, "decision_note": r.decision_note}


# ---------------------------------------------------------------- mutations
def _set_code(s: Session, x: Staff, day: date, code: str, actor: str):
    row = s.get(ShiftAssignment, (x.id, day))
    if row is None:
        row = ShiftAssignment(staff_id=x.id, day=day, department_id=x.department_id, code=code, updated_by=actor); s.add(row)
    else:
        row.code, row.updated_by = code, actor
    if code not in ("OFF",):  # someone no longer off that day cannot stay on call
        for oc in s.execute(select(OnCall).where(OnCall.staff_id == x.id, OnCall.day == day)).scalars():
            _reassign_oncall(s, oc, exclude={x.id})
    if day == today():
        _sync_on_shift(s, x, code)


def _sync_on_shift(s: Session, x: Staff, code: str):
    """Today's roster change updates the live duty board, and therefore staffed capacity."""
    want = code in ("D", "N")
    if x.on_shift != want and x.active:
        x.on_shift = want
        touch(s, x.hospital_id)


def _reassign_oncall(s: Session, oc: OnCall, exclude: set[int]):
    taken = set(s.execute(select(OnCall.staff_id).where(OnCall.department_id == oc.department_id, OnCall.day == oc.day)).scalars()) | exclude
    cand = s.execute(select(ShiftAssignment.staff_id).join(Staff, Staff.id == ShiftAssignment.staff_id).where(
        Staff.role == "nurse", ShiftAssignment.department_id == oc.department_id, ShiftAssignment.day == oc.day,
        ShiftAssignment.code == "OFF").order_by(ShiftAssignment.staff_id)).scalars().all()
    cand = [c for c in cand if c not in taken]
    if cand:
        oc.staff_id = cand[(oc.day.toordinal()) % len(cand)]
    else:
        s.delete(oc)


def validate_request(s: Session, x: Staff, kind: str, start: date, end: date, code: str | None, other: Staff | None):
    t = today()
    h0, h1 = roster_horizon()
    if end < start:
        fail(422, "End date is before start date")
    if kind == "monthly_preference":
        nxt = next_month_start(t)
        if start != nxt:
            fail(422, f"Monthly preferences are submitted for next month ({nxt:%B %Y})")
        deadline = int(setting(s, "roster_request_deadline_day"))
        if t.day > deadline:
            fail(422, f"Preferences for {nxt:%B} were due by the {deadline}th; contact your charge nurse")
        return
    if start < t:
        fail(422, "Requests must be for today or a future date")
    if (end - start).days > 30:
        fail(422, "A single request can cover at most 31 days")
    if kind in ("shift_swap", "oncall_swap"):
        if not other or other.id == x.id:
            fail(422, "Choose a colleague to swap with")
        if other.department_id != x.department_id or not other.active:
            fail(422, "You can only swap with an active colleague on your unit")
        if start != end:
            fail(422, "Swaps are for a single date")
    if kind == "oncall_swap":
        if s.execute(select(OnCall).where(OnCall.staff_id == x.id, OnCall.day == start)).scalar_one_or_none() is None:
            fail(422, "You are not on call on that date")
    if kind == "shift_change" and code not in ("D", "N", "OFF"):
        fail(422, "Choose the shift you would like (Day, Night or Off)")
    dup = s.execute(select(ScheduleRequest).where(ScheduleRequest.staff_id == x.id, ScheduleRequest.status == "pending",
                                                  ScheduleRequest.kind == kind, ScheduleRequest.start_day <= end,
                                                  ScheduleRequest.end_day >= start)).scalar_one_or_none()
    if dup:
        fail(409, "You already have a pending request for these dates")


def apply_request(s: Session, r: ScheduleRequest, actor: str):
    x = s.get(Staff, r.staff_id)
    if r.kind == "monthly_preference":
        return  # recorded for the roster planner; no automatic change
    if r.kind == "shift_swap":
        other = s.get(Staff, r.swap_with_staff_id)
        a, b = s.get(ShiftAssignment, (x.id, r.start_day)), s.get(ShiftAssignment, (other.id, r.start_day))
        ca, cb = a.code if a else "OFF", b.code if b else "OFF"
        if "AL" in (ca, cb) or "EDU" in (ca, cb):
            fail(409, "One of the two shifts is now leave or education; the swap can no longer be applied")
        _set_code(s, x, r.start_day, cb, actor); _set_code(s, other, r.start_day, ca, actor)
        return
    if r.kind == "oncall_swap":
        for oc in s.execute(select(OnCall).where(OnCall.staff_id == x.id, OnCall.day == r.start_day)).scalars():
            if s.execute(select(OnCall).where(OnCall.staff_id == r.swap_with_staff_id, OnCall.day == r.start_day)).scalar_one_or_none():
                fail(409, "That colleague is already on call that day")
            oc.staff_id = r.swap_with_staff_id
        return
    code = {"day_off": "OFF", "annual_leave": "AL"}.get(r.kind, r.requested_code)
    day = r.start_day
    while day <= r.end_day:
        _set_code(s, x, day, code, actor)
        day += timedelta(days=1)


def edu_taken(s: Session, d: Department, day: date) -> int:
    return s.execute(select(func.count()).select_from(EducationBooking).where(EducationBooking.department_id == d.id,
                                                                             EducationBooking.day == day, EducationBooking.status == "booked")).scalar()


def book_education(s: Session, x: Staff, day: date, topic: str, actor) -> EducationBooking:
    t = today()
    _, h1 = roster_horizon()
    if day <= t:
        fail(422, "Education days are booked from tomorrow onward")
    if day > h1:
        fail(422, "Only dates in the published roster (this month and next) can be booked")
    d = s.get(Department, x.department_id)
    if s.execute(select(EducationBooking).where(EducationBooking.staff_id == x.id, EducationBooking.day == day,
                                                EducationBooking.status == "booked")).scalar_one_or_none():
        fail(409, "You already have an education day on that date")
    if edu_taken(s, d, day) >= int(setting(s, "education_slots_per_day")):
        fail(409, "No education places left on your unit for that date")
    row = s.get(ShiftAssignment, (x.id, day))
    prev = row.code if row else "OFF"
    if prev == "AL":
        fail(409, "You are on annual leave that day")
    b = EducationBooking(staff_id=x.id, department_id=d.id, day=day, topic=topic, status="booked", previous_code=prev, created_at=utcnow())
    s.add(b)
    _set_code(s, x, day, "EDU", getattr(actor, "username", actor))
    return b


def cancel_education(s: Session, b: EducationBooking, actor):
    if b.status != "booked":
        fail(409, "This booking is no longer active")
    if b.day <= today():
        fail(409, "Past or same-day education days cannot be cancelled here")
    b.status = "cancelled"
    x = s.get(Staff, b.staff_id)
    row = s.get(ShiftAssignment, (x.id, b.day))
    if row and row.code == "EDU":
        _set_code(s, x, b.day, b.previous_code, getattr(actor, "username", actor))


def sync_account(s: Session, x: Staff):
    """Keep a linked sign-in account's display name and e-mail identical to the staff record."""
    for a in s.execute(select(Account).where(Account.staff_id == x.id)).scalars():
        a.display_name = x.display_name
        a.email = x.email.lower() if x.email else None


def staff_profile(s: Session, x: Staff) -> dict:
    d = s.get(Department, x.department_id) if x.department_id else None
    acc = s.execute(select(Account).where(Account.staff_id == x.id)).scalars().first()
    return {"id": x.id, "code": x.code, "display_name": x.display_name, "role": x.role, "department": d.kind if d else None,
            "on_shift": x.on_shift, "active": x.active, "employee_no": x.employee_no, "email": x.email, "phone": x.phone,
            "gender": x.gender, "nationality": x.nationality, "job_title": x.job_title, "license_no": x.license_no,
            "license_expiry": x.license_expiry.isoformat() if x.license_expiry else None,
            "hire_date": x.hire_date.isoformat() if x.hire_date else None, "certifications": list(x.certifications or []),
            "position": x.position,
            "account": ({"username": acc.username, "status": acc.approval_status, "active": acc.active} if acc else None)}


def roster_for_new(s: Session, x: Staff):
    """A newly added nurse joins the rotation from tomorrow (today stays as the live duty board says)."""
    _, end = roster_horizon()
    t = today()
    off = x.id % 7
    day = t
    while day <= end:
        code = ("D" if x.on_shift else "OFF") if day == t else CYCLE[((day - t).days + off) % 7]
        s.add(ShiftAssignment(staff_id=x.id, day=day, department_id=x.department_id, code=code, updated_by="roster"))
        day += timedelta(days=1)


def release_oncall(s: Session, x: Staff):
    for oc in s.execute(select(OnCall).where(OnCall.staff_id == x.id, OnCall.day >= today())).scalars().all():
        _reassign_oncall(s, oc, exclude={x.id})


def move_unit(s: Session, x: Staff):
    """Future roster days follow the staff member to the new unit; their on-call slots on the old unit are re-covered."""
    release_oncall(s, x)
    for r in s.execute(select(ShiftAssignment).where(ShiftAssignment.staff_id == x.id, ShiftAssignment.day >= today())).scalars():
        r.department_id = x.department_id


def backfill_identities():
    """Databases created before v0.4 have placeholder staff names ("Nurse G-001") and no roster: give them generated
    identities once, keep linked sign-in accounts in step, and publish the roster."""
    from .db import transaction
    with transaction() as s:
        todo = s.execute(select(Staff).where(Staff.employee_no.is_(None), Staff.display_name.op("LIKE")("Nurse _-%") |
                                             Staff.display_name.op("LIKE")("Physician _-%")).order_by(Staff.id)).scalars().all()
        if not todo:
            return 0
        used = s.execute(select(func.max(Staff.employee_no))).scalar()
        factories: dict[str, IdentityFactory] = {}
        for x in todo:
            if x.hospital_id not in factories:
                h = s.get(Hospital, x.hospital_id)
                factories[x.hospital_id] = IdentityFactory(random.Random(f"staff-{x.hospital_id}"), x.hospital_id, h.short_name)
                factories[x.hospital_id].names |= set(s.execute(select(Staff.display_name).where(Staff.hospital_id == x.hospital_id)).scalars())
            f = factories[x.hospital_id]
            n = int(x.code.rsplit("RN", 1)[-1]) - 1 if "-RN" in x.code else int(x.code.rsplit("MD", 1)[-1]) - 1 if "-MD" in x.code else 5
            d = s.get(Department, x.department_id) if x.department_id else None
            ident = f.make(x.role if x.role in ("nurse", "physician") else "nurse", d.kind if d else "general", n)
            while s.execute(select(Staff.id).where(Staff.employee_no == ident["employee_no"])).first():
                f.counter += 1; ident["employee_no"] = f"{f.hid[3:]}{f.counter:05d}"
            for k, v in ident.items():
                setattr(x, k, v)
            sync_account(s, x)
        s.flush()
        for d in s.execute(select(Department)).scalars().all():
            ensure_roster(s, d)
        return len(todo)


def leave_shift_roster(s: Session, x: Staff):
    """Leadership posts (head nurse, director) are not on the 12-hour shift roster: clear future shifts and on-call."""
    release_oncall(s, x)
    for r in s.execute(select(ShiftAssignment).where(ShiftAssignment.staff_id == x.id, ShiftAssignment.day > today())).scalars().all():
        s.delete(r)
    if x.on_shift:
        x.on_shift = False
        touch(s, x.hospital_id)



# ---------------------------------------------------------------- physicians: roster and cross-cover
SAUDI_WEEKEND = (4, 5)  # Friday, Saturday


def build_physician_roster(s: Session, d: Department, docs: list[Staff], rng: random.Random, start: date, end: date):
    """Physician rota per unit: one resident/specialist covers each night (19:00-07:00) and is off the next day;
    on weekdays the others work days (07:00-19:00); at the weekend one physician covers the day; planned leave."""
    if not docs:
        return
    nighters = [x for x in docs if x.position != "consultant"] or docs
    leave = {}
    for x in docs:
        if rng.random() < 0.12:
            a = start + timedelta(days=rng.randint(5, max(5, (end - start).days - 7)))
            leave[x.id] = {a + timedelta(days=k) for k in range(rng.randint(4, 7))}
    prev_night = None
    ni = rng.randrange(len(nighters))
    wi = rng.randrange(len(docs))
    day = start
    while day <= end:
        free = lambda x: day not in leave.get(x.id, ())
        cand = [x for x in nighters if free(x) and x.id != prev_night] or [x for x in docs if free(x)] or docs
        night = cand[ni % len(cand)]; ni += 1
        codes = {}
        weekend = day.weekday() in SAUDI_WEEKEND
        day_docs = [x for x in docs if free(x) and x.id != night.id and x.id != prev_night]
        if weekend and day_docs:
            on = day_docs[wi % len(day_docs)]; wi += 1
            day_docs = [on]
        for x in docs:
            codes[x.id] = "AL" if not free(x) else "N" if x.id == night.id else "D" if x in day_docs else "OFF"
            s.add(ShiftAssignment(staff_id=x.id, day=day, department_id=d.id, code=codes[x.id], updated_by="roster"))
        prev_night = night.id
        day += timedelta(days=1)


def physicians(s: Session, d: Department) -> list[Staff]:
    return s.execute(select(Staff).where(Staff.department_id == d.id, Staff.role == "physician", Staff.active.is_(True)).order_by(Staff.code)).scalars().all()


def ensure_physician_roster(s: Session, d: Department):
    start, end = roster_horizon()
    docs = physicians(s, d)
    ids = [x.id for x in docs] or [-1]
    last = s.execute(select(func.max(ShiftAssignment.day)).where(ShiftAssignment.staff_id.in_(ids))).scalar()
    if last is not None and last >= end:
        return
    build_physician_roster(s, d, docs, random.Random(d.id * 7919 + (last or start).toordinal()), (last + timedelta(days=1)) if last else start, end)
    s.flush()


def physicians_on_duty(s: Session, d: Department, now=None) -> list[Staff]:
    day, code = current_shift(now)
    ids = set(s.execute(select(ShiftAssignment.staff_id).join(Staff, Staff.id == ShiftAssignment.staff_id).where(
        Staff.department_id == d.id, Staff.role == "physician", ShiftAssignment.day == day, ShiftAssignment.code == code)).scalars())
    return [x for x in physicians(s, d) if x.id in ids]


def physician_grid(s: Session, d: Department, start: date, end: date) -> dict:
    docs = physicians(s, d)
    cells = s.execute(select(ShiftAssignment).where(ShiftAssignment.staff_id.in_([x.id for x in docs] or [-1]),
                                                    ShiftAssignment.day.between(start, end))).scalars().all()
    by = {}
    for c in cells:
        by.setdefault(c.staff_id, {})[c.day.isoformat()] = c.code
    days = [(start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)]
    rows = []
    for x in docs:
        codes = [by.get(x.id, {}).get(dd) for dd in days]
        rows.append({**staff_brief(x), "codes": codes, "shifts": sum(1 for c in codes if c in ("D", "N")),
                     "nights": sum(1 for c in codes if c == "N"), "leave": sum(1 for c in codes if c == "AL")})
    cov = {}
    for dd in days:
        c = {k: sum(1 for r in rows if r["codes"][days.index(dd)] == k) for k in ("D", "N", "AL", "EDU")}
        c["status"] = "unsafe" if c["N"] < 1 or c["D"] < 1 else "ok"
        cov[dd] = c
    return {"department": d.kind, "start": start.isoformat(), "end": end.isoformat(), "days": days, "staff": rows, "coverage": cov,
            "plan_per_shift": 1, "safe_minimum": 1, "beds_per_nurse": d.beds_per_nurse, "occupied": 0, "shifts_per_month": 0}
