"""Shift patient assignments (charge nurse) and attending physicians.

The charge nurse assigns patients to the nurses on shift. The suggestion balances, in this order:
competency (ventilated / high-acuity patients go to nurses with critical-care credentials), patient acuity and the
unit's nurse-to-patient ratio, continuity (keep yesterday's nurse when they are on shift), and unit geography
(neighbouring beds go to the same nurse). The charge nurse reviews the suggestion and can change any pairing."""
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from .tables import Patient, Staff, Department, Bed, Room, Assessment, VitalSign

CHARGE_WEIGHT = 0.5  # the charge nurse coordinates the shift and takes a lighter caseload


def _bed_order(s: Session, d: Department) -> dict[str, tuple[int, str]]:
    rows = s.execute(select(Bed.patient_id, Bed.label).join(Room, Room.id == Bed.room_id)
                     .where(Room.department_id == d.id, Bed.patient_id.is_not(None)).order_by(Room.label, Bed.label)).all()
    return {pid: (i, label) for i, (pid, label) in enumerate(rows)}


def patient_rows(s: Session, d: Department) -> list[dict]:
    pts = s.execute(select(Patient).where(Patient.hospital_id == d.hospital_id, Patient.status == "admitted",
                                          Patient.department_kind == d.kind)).scalars().all()
    ids = [p.id for p in pts] or ["-"]
    levels = {}
    for a in s.execute(select(Assessment).where(Assessment.patient_id.in_(ids)).order_by(Assessment.seq)).scalars():
        if a.review:
            levels[a.patient_id] = a.review["confirmed_level"]
    news = {}
    for v in s.execute(select(VitalSign).where(VitalSign.patient_id.in_(ids)).order_by(VitalSign.taken_at)).scalars():
        news[v.patient_id] = v.news2
    order = _bed_order(s, d)
    out = []
    for p in pts:
        lvl, n2 = levels.get(p.id), news.get(p.id)
        acu = {1: 4, 2: 3, 3: 2, 4: 1, 5: 1}.get(lvl, 2) + (2 if p.needs_vent else 0) + (1 if p.needs_isolation else 0) \
            + (2 if (n2 or 0) >= 7 else 1 if (n2 or 0) >= 5 else 0) + (1 if p.pregnancy_status == "pregnant" else 0)
        idx, label = order.get(p.id, (10_000, "—"))
        out.append({"id": p.id, "name": p.full_name, "bed": label, "bed_index": idx, "level": lvl, "news2": n2, "vent": p.needs_vent,
                    "isolation": p.needs_isolation, "pregnant": p.pregnancy_status == "pregnant", "acuity": acu,
                    "assigned_staff_id": p.assigned_staff_id})
    out.sort(key=lambda r: r["bed_index"])
    return out


def nurses_on_shift(s: Session, d: Department) -> list[Staff]:
    return s.execute(select(Staff).where(Staff.department_id == d.id, Staff.role == "nurse", Staff.on_shift.is_(True),
                                         Staff.active.is_(True)).order_by(Staff.code)).scalars().all()


def competent(n: Staff, p: dict, kind: str) -> bool:
    certs = set(n.certifications or [])
    if p["vent"] or (p["level"] in (1, 2) and kind == "icu"):
        return bool({"ACLS", "CCRN"} & certs) or "Critical Care" in (n.job_title or "")
    return True


def suggest(s: Session, d: Department, keep_continuity: bool = True) -> dict[str, int | None]:
    pts = patient_rows(s, d)
    nurses = nurses_on_shift(s, d)
    if not nurses:
        return {p["id"]: None for p in pts}
    weight = {n.id: CHARGE_WEIGHT if n.position == "charge_nurse" else 1.0 for n in nurses}
    target = sum(p["acuity"] for p in pts) / max(0.5, sum(weight.values()))
    load = {n.id: 0.0 for n in nurses}
    count = {n.id: 0 for n in nurses}
    beds: dict[int, list[int]] = {n.id: [] for n in nurses}
    by_id = {n.id: n for n in nurses}
    plan: dict[str, int | None] = {}
    rest = []
    for p in pts:  # continuity first
        cur = p["assigned_staff_id"]
        if keep_continuity and cur in by_id and competent(by_id[cur], p, d.kind) and load[cur] + p["acuity"] <= target * weight[cur] * 1.25 \
                and count[cur] < d.beds_per_nurse:
            plan[p["id"]] = cur; load[cur] += p["acuity"]; count[cur] += 1; beds[cur].append(p["bed_index"])
        else:
            rest.append(p)
    for p in rest:  # then competency, acuity balance and geography
        best, best_score = None, None
        for n in nurses:
            if not competent(n, p, d.kind):
                continue
            over = (load[n.id] + p["acuity"]) / max(0.1, target * weight[n.id])
            dist = (abs(p["bed_index"] - sum(beds[n.id]) / len(beds[n.id])) / max(1, len(pts))) if beds[n.id] else 0.15
            ratio_pen = 1.0 if count[n.id] >= d.beds_per_nurse * (0.5 if n.position == "charge_nurse" else 1) else 0
            score = over + 0.8 * dist + ratio_pen
            if best_score is None or score < best_score:
                best, best_score = n.id, score
        plan[p["id"]] = best
        if best is not None:
            load[best] += p["acuity"]; count[best] += 1; beds[best].append(p["bed_index"])
    return plan


def apply(s: Session, plan: dict[str, int | None]):
    for pid, sid in plan.items():
        p = s.get(Patient, pid)
        if p is not None:
            p.assigned_staff_id = sid


def reassign_after_shift_change(s: Session, d: Department):
    """At handover the outgoing nurses' patients are re-assigned (draft for the incoming charge nurse to review)."""
    on = {n.id for n in nurses_on_shift(s, d)}
    for p in s.execute(select(Patient).where(Patient.hospital_id == d.hospital_id, Patient.status == "admitted",
                                             Patient.department_kind == d.kind)).scalars():
        if p.assigned_staff_id not in on:
            p.assigned_staff_id = None
    s.flush()
    apply(s, suggest(s, d))


def board(s: Session, d: Department) -> dict:
    pts = patient_rows(s, d)
    nurses = nurses_on_shift(s, d)
    names = {n.id: n.display_name for n in nurses}
    rows = []
    for n in nurses:
        mine = [p for p in pts if p["assigned_staff_id"] == n.id]
        rows.append({"id": n.id, "name": n.display_name, "title": n.job_title, "position": n.position, "certifications": list(n.certifications or []),
                     "patients": len(mine), "acuity": sum(p["acuity"] for p in mine), "beds": [p["bed"] for p in mine],
                     "over_ratio": len(mine) > d.beds_per_nurse})
    for p in pts:
        p["assigned_name"] = names.get(p["assigned_staff_id"])
    return {"department": d.kind, "beds_per_nurse": d.beds_per_nurse, "nurses": rows, "patients": pts,
            "unassigned": sum(1 for p in pts if p["assigned_staff_id"] not in names),
            "target_acuity": round(sum(p["acuity"] for p in pts) / max(0.5, sum(CHARGE_WEIGHT if n.position == "charge_nurse" else 1 for n in nurses)), 1) if nurses else None}


# ---------------------------------------------------------------- attending physicians
def least_loaded_physician(s: Session, hospital_id: str, kind: str, prefer: int | None = None) -> int | None:
    d = s.execute(select(Department).where(Department.hospital_id == hospital_id, Department.kind == kind)).scalar_one_or_none()
    if d is None:
        return None
    docs = s.execute(select(Staff.id).where(Staff.department_id == d.id, Staff.role == "physician", Staff.active.is_(True))
                     .order_by(Staff.code)).scalars().all()
    if not docs:
        return None
    if prefer in docs:
        return prefer
    load = dict(s.execute(select(Patient.attending_staff_id, func.count()).where(Patient.attending_staff_id.in_(docs),
                                                                                 Patient.status == "admitted").group_by(Patient.attending_staff_id)).all())
    return min(docs, key=lambda x: (load.get(x, 0), x))
