"""Shift assignments (charge nurse), nursing leadership overview, outpatient clinics and the physician worklist."""
from datetime import datetime, timedelta
from typing import Literal
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, func
from . import config, assignments, staffing, workflow
from .db import transaction, utcnow, aware, lock_hospitals
from .security import User, current_user, require, fail, nurse_rank, NURSE_RANK
from .permissions import allow, can, need
from .tables import Patient, Staff, Department, Appointment, Assessment, CareMessage, LabResult, ProgressNote, Account
from .inventory import audit, department, dept_state

api = APIRouter(prefix="/api")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _unit(s, u: User, kind: str | None) -> Department:
    """A nurse's own unit; the director of nursing (and admin) may open any unit of the hospital."""
    if u.role == "nurse" and nurse_rank(u) < NURSE_RANK["director_of_nursing"] and u.department_id:
        return s.get(Department, u.department_id)
    if not u.hospital_id:
        fail(422, "Choose a hospital")
    return department(s, u.hospital_id, kind or "general")


# ------------------------------------------------------------------ shift assignments
@api.get("/assignments")
def get_assignments(kind: Literal["general", "icu"] | None = None, u: User = Depends(allow("assignments.view"))):
    with transaction() as s:
        d = _unit(s, u, kind)
        return {**assignments.board(s, d), "can_edit": can(u, "assignments.edit")}


@api.post("/assignments/suggest")
def suggest(kind: Literal["general", "icu"] | None = None, keep_continuity: bool = True, u: User = Depends(allow("assignments.edit"))):
    with transaction() as s:
        d = _unit(s, u, kind)
        return {"plan": assignments.suggest(s, d, keep_continuity)}


class AssignIn(Strict):
    kind: Literal["general", "icu"] | None = None
    plan: dict[str, int | None]


@api.post("/assignments")
def save_assignments(b: AssignIn, u: User = Depends(allow("assignments.edit"))):
    with transaction() as s:
        d = _unit(s, u, b.kind)
        lock_hospitals(s, d.hospital_id)
        on = {n.id for n in assignments.nurses_on_shift(s, d)}
        changed = 0
        for pid, sid in b.plan.items():
            p = s.get(Patient, pid)
            if not p or p.hospital_id != d.hospital_id or p.department_kind != d.kind or p.status != "admitted":
                fail(422, f"Patient {pid} is not on this unit")
            if sid is not None and sid not in on:
                fail(422, "Patients can only be assigned to nurses on the current shift")
            if p.assigned_staff_id != sid:
                p.assigned_staff_id = sid; changed += 1
        audit(s, u, "assignments_published", f"{d.hospital_id}/{d.kind}", f"{changed} changed", hospital_id=d.hospital_id)
        return {**assignments.board(s, d), "changed": changed, "can_edit": True}


# ------------------------------------------------------------------ nursing leadership overview
@api.get("/nursing/overview")
def nursing_overview(u: User = Depends(allow("nursing.overview"))):
    with transaction() as s:
        q = select(Department).where(Department.hospital_id == u.hospital_id)
        if nurse_rank(u) < NURSE_RANK["director_of_nursing"]:
            q = q.where(Department.id == u.department_id)
        units = []
        day, code = staffing.current_shift()
        for d in s.execute(q.order_by(Department.kind)).scalars():
            st = dept_state(s, d)
            safe = -(-st["occupied"] // d.beds_per_nurse)
            charge = s.execute(select(Staff).where(Staff.department_id == d.id, Staff.on_shift.is_(True), Staff.position == "charge_nurse")).scalars().first()
            head = s.execute(select(Staff).where(Staff.department_id == d.id, Staff.position == "head_nurse")).scalars().first()
            leaders = s.execute(select(func.count()).select_from(Staff).where(Staff.department_id == d.id, Staff.role == "nurse",
                                                                             Staff.position.in_(("staff_nurse", "charge_nurse")), Staff.active.is_(True))).scalar()
            from .tables import ScheduleRequest
            pending = s.execute(select(func.count()).select_from(ScheduleRequest).join(Staff, Staff.id == ScheduleRequest.staff_id)
                                .where(Staff.department_id == d.id, ScheduleRequest.status == "pending")).scalar()
            incidents = s.execute(select(func.count()).select_from(ProgressNote).join(Patient, Patient.id == ProgressNote.patient_id)
                                  .where(Patient.hospital_id == d.hospital_id, Patient.department_kind == d.kind, ProgressNote.incident.is_(True),
                                         ProgressNote.created_at >= utcnow() - timedelta(days=7))).scalar()
            units.append({"kind": d.kind, "name": d.name, "occupied": st["occupied"], "staffed": st["staffed"], "nurses_on_shift": st["nurses_on_shift"],
                          "plan_per_shift": d.nurses_per_shift, "safe_minimum": safe, "beds_per_nurse": d.beds_per_nurse,
                          "status": "unsafe" if st["nurses_on_shift"] < safe else "below_plan" if st["nurses_on_shift"] < (d.nurses_per_shift or 0) else "ok",
                          "charge_nurse": charge.display_name if charge else None, "head_nurse": head.display_name if head else None,
                          "bedside_nurses": leaders, "pending_requests": pending, "incidents_7d": incidents})
        return {"shift": {"day": day.isoformat(), "code": code}, "units": units}


@api.get("/nursing/incidents")
def incidents(u: User = Depends(allow("nursing.incidents"))):
    with transaction() as s:
        q = select(ProgressNote, Patient).join(Patient, Patient.id == ProgressNote.patient_id).where(
            Patient.hospital_id == u.hospital_id, ProgressNote.incident.is_(True))
        if nurse_rank(u) < NURSE_RANK["director_of_nursing"] and u.department_id:
            q = q.where(Patient.department_kind == s.get(Department, u.department_id).kind)
        return [{"id": n.id, "patient_id": p.id, "patient": p.full_name, "type": n.incident_type, "author": n.author_name,
                 "at": aware(n.created_at).isoformat(), "data": n.sections.get("D", ""), "action": n.sections.get("A", "")}
                for n, p in s.execute(q.order_by(ProgressNote.created_at.desc()).limit(100)).all()]


# ------------------------------------------------------------------ outpatient clinics
def _appt_dict(s, a: Appointment, p: Patient, doc: Staff | None) -> dict:
    return {"id": a.id, "patient_id": p.id, "patient": p.full_name, "mrn": p.mrn, "age": p.age, "sex": p.sex, "clinic": a.clinic,
            "physician": doc.display_name if doc else None, "physician_staff_id": a.physician_staff_id,
            "start_at": aware(a.start_at).isoformat(), "reason": a.reason, "status": a.status, "outcome": a.outcome,
            "pregnant": p.pregnancy_status == "pregnant", "allergies": p.allergies, "blood_type": p.blood_type,
            "patient_status": p.status}


@api.get("/outpatients")
def outpatients(day: str | None = None, mine: bool = False, u: User = Depends(allow("outpatient.view"))):
    """Clinic list for one day (today by default)."""
    with transaction() as s:
        local = datetime.fromisoformat(day).date() if day else datetime.now(config.TIMEZONE).date()
        start = datetime.combine(local, datetime.min.time(), config.TIMEZONE)
        q = select(Appointment, Patient).join(Patient, Patient.id == Appointment.patient_id).where(
            Appointment.hospital_id == u.hospital_id, Patient.hospital_id == u.hospital_id, Appointment.start_at >= start, Appointment.start_at < start + timedelta(days=1))
        if mine and u.staff_id:
            q = q.where(Appointment.physician_staff_id == u.staff_id)
        rows = s.execute(q.order_by(Appointment.start_at)).all()
        docs = {d.id: d for d in s.execute(select(Staff).where(Staff.id.in_({a.physician_staff_id for a, _ in rows} or {-1}))).scalars()}
        out = [_appt_dict(s, a, p, docs.get(a.physician_staff_id)) for a, p in rows]
        return {"day": local.isoformat(), "appointments": out,
                "counts": {k: sum(1 for x in out if x["status"] == k) for k in ("booked", "arrived", "in_consultation", "completed", "no_show")}}


class ApptIn(Strict):
    action: Literal["arrive", "start", "complete", "no_show", "refer_ed"]
    outcome: str = Field(default="", max_length=300)


@api.post("/appointments/{aid}")
def appointment_action(aid: int, b: ApptIn, u: User = Depends(allow("outpatient.update"))):
    with transaction() as s:
        a = s.get(Appointment, aid) or fail(404, "Appointment not found")
        if a.hospital_id != u.hospital_id:
            fail(403, "This appointment belongs to another hospital")
        lock_hospitals(s,a.hospital_id); s.refresh(a)
        p = s.get(Patient, a.patient_id)
        if not p or p.hospital_id != a.hospital_id:
            fail(403, "Patient is no longer in this hospital's care")
        allowed = {"arrive": ("booked",), "no_show": ("booked",), "start": ("arrived",), "complete": ("in_consultation",),
                   "refer_ed": ("arrived", "in_consultation")}[b.action]
        if a.status not in allowed:
            fail(409, f"Not possible while the appointment is {a.status.replace('_', ' ')}")
        if b.action in ("start", "complete", "refer_ed") and not can(u, "outpatient.consult"):
            fail(403, "Only the physician can start, complete or refer a consultation")
        if b.action in ("start", "complete", "refer_ed") and (not u.staff_id or (a.physician_staff_id != u.staff_id and u.position != "consultant")):
            fail(403, "Consultation requires the assigned physician or consultant coverage")
        now = utcnow()
        if b.action == "arrive":
            a.status, a.arrived_at = "arrived", now
        elif b.action == "no_show":
            a.status = "no_show"
        elif b.action == "start":
            a.status = "in_consultation"
        elif b.action == "complete":
            a.status, a.completed_at, a.outcome = "completed", now, b.outcome.strip() or "Reviewed"
        else:  # clinic → emergency department: opens an encounter that goes through triage (Model 1)
            if p.status in ("waiting", "admitted", "in_transit"):
                fail(409, "The patient already has an active encounter")
            a.status, a.completed_at, a.outcome = "completed", now, ("Referred to the emergency department. " + b.outcome).strip()
            p.status, p.created_at, p.created_by, p.discharged_at = "waiting", now, u.username, None
            p.department_kind = p.specialty = p.cleared_assessment_id = None
            p.needs_vent = p.needs_isolation = p.needs_advanced = False
            from .ed_encounters import open_encounter
            open_encounter(s,p,u.username)
        audit(s, u, f"appointment_{b.action}", p.id, a.clinic, hospital_id=a.hospital_id)
        doc = s.get(Staff, a.physician_staff_id) if a.physician_staff_id else None
        return _appt_dict(s, a, p, doc)


# ------------------------------------------------------------------ physician worklist
@api.get("/physician/worklist")
def worklist(u: User = Depends(allow("physician.worklist"))):
    with transaction() as s:
        me = u.staff_id
        mine = s.execute(select(Patient).where(Patient.hospital_id == u.hospital_id, Patient.status == "admitted",
                                               Patient.attending_staff_id == me)).scalars().all() if me else []
        ids = [p.id for p in mine] or ["-"]
        waiting = s.execute(select(Patient).where(Patient.hospital_id == u.hospital_id, Patient.status == "waiting")).scalars().all()
        latest = {}
        for a in s.execute(select(Assessment).where(Assessment.patient_id.in_([p.id for p in waiting] or ["-"])).order_by(Assessment.seq)).scalars():
            latest[a.patient_id] = a
        to_confirm = [{"id": p.id, "name": p.full_name, "ai_level": latest[p.id].result.get("suggested_level"),
                       "safety_level": workflow.safety_level(latest[p.id].result),
                       "action": latest[p.id].result["screen"]["action"], "since": aware(latest[p.id].created_at).isoformat()}
                      for p in waiting if p.id in latest and not latest[p.id].review]
        to_confirm.sort(key=lambda x: (x["safety_level"] or 9, x["ai_level"] or 9))
        to_triage = [{"id": p.id, "name": p.full_name, "since": aware(p.created_at).isoformat()} for p in waiting if p.id not in latest]
        msgs = s.execute(select(CareMessage, Patient).join(Patient, Patient.id == CareMessage.patient_id).where(
            Patient.hospital_id == u.hospital_id, CareMessage.to_role.in_(("physician", "all")), CareMessage.author_role != "physician",
            CareMessage.acknowledged_at.is_(None), Patient.id.in_(ids)).order_by(CareMessage.priority.desc(), CareMessage.created_at)).all()
        labs = s.execute(select(LabResult, Patient).join(Patient, Patient.id == LabResult.patient_id).where(
            Patient.id.in_(ids), LabResult.flag != "", LabResult.acknowledged_by.is_(None))
            .order_by(LabResult.resulted_at.desc()).limit(40)).all()
        appts = s.execute(select(func.count()).select_from(Appointment).where(
            Appointment.physician_staff_id == me, Appointment.status.in_(("booked", "arrived", "in_consultation")),
            Appointment.start_at >= datetime.combine(datetime.now(config.TIMEZONE).date(), datetime.min.time(), config.TIMEZONE))).scalar() if me else 0
        return {"my_inpatients": len(mine), "clinic_today": appts, "to_confirm": to_confirm, "to_triage": to_triage,
                "messages": [{"id": m.id, "patient_id": p.id, "patient": p.full_name, "from": m.author_name, "priority": m.priority,
                              "body": m.body, "at": aware(m.created_at).isoformat()} for m, p in msgs],
                "results": [{"id": l.id, "patient_id": p.id, "patient": p.full_name, "test": l.test, "value": l.value, "unit": l.unit,
                             "flag": l.flag, "at": aware(l.resulted_at).isoformat()} for l, p in labs]}


# ------------------------------------------------------------------ booking clinic appointments
CLINIC_NAMES = ["Internal Medicine Clinic", "Diabetes & Endocrine Clinic", "Cardiology Clinic", "Respiratory Clinic", "Antenatal Clinic",
                "Post-discharge Follow-up"]
SLOT_MIN, FIRST, LAST = 20, (8, 0), (15, 40)


@api.get("/clinics")
def clinics(day: str | None = None, physician_staff_id: int | None = None, u: User = Depends(allow("outpatient.view"))):
    with transaction() as s:
        docs = s.execute(select(Staff).join(Department, Department.id == Staff.department_id).where(
            Department.hospital_id == u.hospital_id, Department.kind == "general", Staff.role == "physician", Staff.active.is_(True))
            .order_by(Staff.display_name)).scalars().all()
        local = datetime.fromisoformat(day).date() if day else datetime.now(config.TIMEZONE).date()
        taken = []
        if physician_staff_id:
            start = datetime.combine(local, datetime.min.time(), config.TIMEZONE)
            taken = [aware(a).astimezone(config.TIMEZONE).strftime("%H:%M") for a in s.execute(select(Appointment.start_at).where(
                Appointment.physician_staff_id == physician_staff_id, Appointment.start_at >= start, Appointment.start_at < start + timedelta(days=1),
                Appointment.status.not_in(("cancelled",)))).scalars()]
        slots = []
        t = datetime.combine(local, datetime.min.time()).replace(hour=FIRST[0], minute=FIRST[1])
        while (t.hour, t.minute) <= LAST:
            slots.append(t.strftime("%H:%M")); t += timedelta(minutes=SLOT_MIN)
        return {"clinics": CLINIC_NAMES, "physicians": [{"id": x.id, "name": x.display_name, "title": x.job_title} for x in docs],
                "day": local.isoformat(), "slots": slots, "taken": taken}


class BookIn(Strict):
    patient_id: str
    clinic: str = Field(min_length=3, max_length=60)
    physician_staff_id: int
    day: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    time: str = Field(pattern=r"^\d{2}:\d{2}$")
    reason: str = Field(default="", max_length=200)


@api.post("/appointments")
def book(b: BookIn, u: User = Depends(allow("appointment.book"))):
    with transaction() as s:
        p = s.get(Patient, b.patient_id) or fail(404, "Patient not found")
        if p.hospital_id != u.hospital_id:
            fail(403, "This patient is registered at another hospital")
        doc = s.get(Staff, b.physician_staff_id)
        if not doc or doc.hospital_id != u.hospital_id or doc.role != "physician":
            fail(422, "Choose a physician of this hospital")
        h, m = map(int, b.time.split(":"))
        local = datetime.fromisoformat(b.day).replace(hour=h, minute=m, tzinfo=config.TIMEZONE)
        if (h, m) < FIRST or (h, m) > LAST or m % SLOT_MIN:
            fail(422, "Clinic slots are every 20 minutes from 08:00 to 15:40")
        if local < datetime.now(config.TIMEZONE) - timedelta(minutes=5):
            fail(422, "Choose a time in the future")
        if s.execute(select(Appointment).where(Appointment.physician_staff_id == doc.id, Appointment.start_at == local,
                                               Appointment.status != "cancelled")).first():
            fail(409, "That slot is already booked")
        a = Appointment(hospital_id=u.hospital_id, patient_id=p.id, clinic=b.clinic, physician_staff_id=doc.id, start_at=local,
                        reason=b.reason.strip(), status="booked")
        s.add(a); s.flush()
        audit(s, u, "appointment_booked", p.id, f"{b.clinic} {b.day} {b.time}", hospital_id=u.hospital_id)
        return _appt_dict(s, a, p, doc)
