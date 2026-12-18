"""Nursing shift board and patient chart API (own hospital only; nurses and clinicians)."""
from datetime import datetime, timedelta, date
from typing import Literal
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, func
from . import config
from .db import transaction, utcnow, aware, lock_hospitals
from .security import User, current_user, require, clinical_scope, fail, patient_scope, restricted_unit
from .access_policy import chart_scope
from .permissions import allow, can, need
from .tables import (Patient, Staff, Account, Department, Bed, Room, VitalSign, MedOrder, MedAdmin, ClinicalOrder, LabResult,
                     IntakeOutput, Assessment, Allocation, ProgressNote, CareMessage, CarePlan)
from .inventory import audit, dept_state, department
from . import clinical, staffing, workflow

api = APIRouter(prefix="/api")
SEV = {"critical": 4, "high": 3, "medium": 2, "info": 1}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _me(s, u: User):
    a = s.get(Account, u.username)
    st = s.get(Staff, a.staff_id) if a and a.staff_id else None
    return st


def _patient(s, pid, u) -> Patient:
    p = s.get(Patient, pid) or fail(404, "Patient not found")
    chart_scope(s,u,p)
    return p


def _vitals_dict(v: VitalSign) -> dict:
    d = {k: getattr(v, k) for k in ("hr", "sbp", "dbp", "rr", "spo2", "temp", "on_oxygen", "consciousness", "pain", "glucose", "news2", "recorded_by", "source")}
    d["taken_at"] = aware(v.taken_at).isoformat()
    d["parts"] = clinical.news2_parts(d)
    d["risk"] = clinical.news2_risk(v.news2, d["parts"])
    return d


def _discipline(role: str) -> str:
    return "physician" if role == "clinician" else "nursing"


def _summaries(s, patients: list[Patient], now: datetime, role: str | None = None) -> list[dict]:
    ids = [p.id for p in patients]
    if not ids:
        return []
    unread, urgent = {}, {}
    if role:
        disc = _discipline(role)
        for m in s.execute(select(CareMessage).where(CareMessage.patient_id.in_(ids), CareMessage.acknowledged_at.is_(None),
                                                     CareMessage.to_role.in_((disc, "all")), CareMessage.author_role != disc)).scalars():
            unread[m.patient_id] = unread.get(m.patient_id, 0) + 1
            urgent[m.patient_id] = urgent.get(m.patient_id) or m.priority == "urgent"
    beds = {b.patient_id: (b.label, r.label, r.isolation) for b, r in s.execute(select(Bed, Room).join(Room, Room.id == Bed.room_id)
                                                                              .where(Bed.patient_id.in_(ids), Bed.status == "occupied")).all()}
    vitals = {}
    for v in s.execute(select(VitalSign).where(VitalSign.patient_id.in_(ids), VitalSign.taken_at >= now - timedelta(hours=24))
                       .order_by(VitalSign.patient_id, VitalSign.taken_at)).scalars():
        vitals.setdefault(v.patient_id, []).append(v)
    missing = [i for i in ids if i not in vitals]
    if missing:  # fall back to the latest reading ever
        for v in s.execute(select(VitalSign).where(VitalSign.patient_id.in_(missing)).order_by(VitalSign.taken_at)).scalars():
            vitals[v.patient_id] = [v]
    orders = s.execute(select(MedOrder).where(MedOrder.patient_id.in_(ids), MedOrder.status == "active")).scalars().all()
    given = {(a.order_id, aware(a.scheduled_at)) for a in s.execute(select(MedAdmin).where(
        MedAdmin.order_id.in_([o.id for o in orders] or [-1]), MedAdmin.scheduled_at >= now - timedelta(hours=26))).scalars()}
    meds = {}
    for o in orders:
        for t in clinical.slots(o, now - timedelta(hours=24), now + timedelta(minutes=60)):
            if (o.id, t) not in given:
                k = "overdue" if t < now - timedelta(minutes=60) else "due"
                meds.setdefault(o.patient_id, {"due": 0, "overdue": 0})[k] += 1
    corders = {}
    for o in s.execute(select(ClinicalOrder).where(ClinicalOrder.patient_id.in_(ids), ClinicalOrder.status.in_(("new", "acknowledged")))).scalars():
        c = corders.setdefault(o.patient_id, {"new": 0, "tasks_due": 0, "tasks_overdue": 0})
        if o.status == "new": c["new"] += 1
        if o.category in ("nursing", "lab") and o.due_at:
            if aware(o.due_at) < now - timedelta(minutes=30): c["tasks_overdue"] += 1
            elif aware(o.due_at) <= now + timedelta(hours=1): c["tasks_due"] += 1
    labs = {}
    for l in s.execute(select(LabResult).where(LabResult.patient_id.in_(ids), LabResult.acknowledged_by.is_(None))).scalars():
        x = labs.setdefault(l.patient_id, {"unack": 0, "abnormal": 0, "critical": 0})
        x["unack"] += 1
        if l.flag: x["abnormal"] += 1
        if l.flag in ("HH", "LL"): x["critical"] += 1
    nurses = {st.id: st.display_name for st in s.execute(select(Staff).where(Staff.id.in_(
        {p.assigned_staff_id for p in patients if p.assigned_staff_id} | {p.attending_staff_id for p in patients if p.attending_staff_id} or {-1}))).scalars()}
    levels, last_assess, pending, provisional = {}, {}, {}, {}
    for a in s.execute(select(Assessment).where(Assessment.patient_id.in_(ids)).order_by(Assessment.seq)).scalars():
        levels[a.patient_id] = (a.review or {}).get("confirmed_level") or levels.get(a.patient_id)
        last_assess[a.patient_id] = aware(a.created_at)
        pending[a.patient_id] = a.review is None
        provisional[a.patient_id] = workflow.safety_level(a.result) if a.review is None else None
    out = []
    for p in patients:
        vs = vitals.get(p.id, [])
        last = vs[-1] if vs else None
        lv = _vitals_dict(last) if last else None
        interval = clinical.vitals_interval_hours(p.department_kind or "general", last.news2 if last else None)
        vit_due_at = (aware(last.taken_at) + timedelta(hours=interval)) if last else now
        m, c, lb = meds.get(p.id, {"due": 0, "overdue": 0}), corders.get(p.id, {"new": 0, "tasks_due": 0, "tasks_overdue": 0}), labs.get(p.id, {"unack": 0, "abnormal": 0, "critical": 0})
        alerts = []
        if lv and lv["news2"] is not None:
            if lv["news2"] >= 7: alerts.append(("critical", f"NEWS2 {lv['news2']} — emergency response"))
            if lv["news2"] >= 5 and (p.id not in last_assess or last_assess[p.id] < aware(last.taken_at)):
                alerts.append(("high", "Condition changed — reassess the triage level"))
            elif lv["news2"] >= 5: alerts.append(("high", f"NEWS2 {lv['news2']} — urgent review"))
            elif lv["risk"] == "low-medium": alerts.append(("medium", "Single vital parameter in red zone"))
        if p.status == "admitted" and vit_due_at < now: alerts.append(("medium", "Observations overdue"))
        if m["overdue"]: alerts.append(("high", f"{m['overdue']} medication dose{'s' if m['overdue'] > 1 else ''} overdue"))
        if lb["critical"]: alerts.append(("high", "Critical lab result to acknowledge"))
        elif lb["abnormal"]: alerts.append(("medium", f"{lb['abnormal']} abnormal result{'s' if lb['abnormal'] > 1 else ''} to acknowledge"))
        if c["new"]: alerts.append(("info", f"{c['new']} new order{'s' if c['new'] > 1 else ''}"))
        if pending.get(p.id): alerts.append(("high", "Triage level waiting for physician confirmation"))
        if c["tasks_overdue"]: alerts.append(("medium", f"{c['tasks_overdue']} task{'s' if c['tasks_overdue'] > 1 else ''} overdue"))
        if unread.get(p.id):
            n_ = unread[p.id]
            alerts.append(("high" if urgent.get(p.id) else "info", f"{n_} message{'s' if n_ > 1 else ''} from the care team"))
        bed = beds.get(p.id)
        out.append({"id": p.id, "mrn": p.mrn, "full_name": p.full_name, "age": p.age, "sex": p.sex, "status": p.status,
                    "department_kind": p.department_kind, "diagnosis": p.diagnosis, "allergies": p.allergies, "conditions": p.conditions,
                    "bed": bed[0] if bed else None, "room": bed[1] if bed else None,
                    "flags": {"fall_risk": p.fall_risk, "allergy": bool(p.allergies and p.allergies != "NKDA"), "isolation": p.needs_isolation,
                              "ventilator": p.needs_vent, "pregnant": p.pregnancy_status == "pregnant"},
                    "blood_type": p.blood_type, "pregnancy_status": p.pregnancy_status, "gestation_weeks": p.gestation_weeks,
                    "confirmed_level": levels.get(p.id), "provisional_level": provisional.get(p.id), "assigned_staff_id": p.assigned_staff_id, "assigned_nurse": nurses.get(p.assigned_staff_id),
                    "attending_staff_id": p.attending_staff_id, "attending": nurses.get(p.attending_staff_id),
                    "vitals": lv, "trend": [{"t": aware(v.taken_at).isoformat(), "news2": v.news2, "hr": v.hr, "spo2": v.spo2, "sbp": v.sbp} for v in vs[-8:]],
                    "vitals_due_at": vit_due_at.isoformat(), "meds": m, "orders": c, "labs": lb,
                    "alerts": [{"severity": a, "text": t} for a, t in sorted(alerts, key=lambda x: -SEV[x[0]])],
                    "severity": max((a for a, _ in alerts), key=lambda x: SEV[x], default="ok")})
    return out


@api.get("/ward/board")
def board(u: User = Depends(allow("ward.board")), scope: Literal["mine", "ward"] = "mine", kind: Literal["general", "icu"] | None = None):
    now = utcnow()
    with transaction() as s:
        me = _me(s, u)
        my_kind = None
        if me and me.department_id:
            my_kind = s.get(Department, me.department_id).kind
        if scope == "mine" and my_kind:
            kind = my_kind  # "My patients" is always shown under the nurse's own rostered unit
        kind = kind or my_kind or "general"
        restricted=restricted_unit(s,u)
        if restricted and kind!=restricted: fail(403,"Unit is outside your assigned clinical scope")
        if scope == "mine" and not me:
            scope = "ward"
        q = select(Patient).where(Patient.hospital_id == u.hospital_id, Patient.status == "admitted")
        covering: set[str] = set()
        if u.role == "clinician" and scope == "mine":
            # own (attending) patients, plus — while on duty — the unit's patients whose attending is off duty (cross-cover)
            q_own = q.where(Patient.attending_staff_id == me.id)
            patients = s.execute(q_own).scalars().all()
            if me.on_shift and my_kind:
                off = [x.id for x in staffing.physicians(s, s.get(Department, me.department_id)) if not x.on_shift]
                cov = s.execute(q.where(Patient.department_kind == my_kind, Patient.attending_staff_id.in_(off or [-1]))).scalars().all()
                covering = {p.id for p in cov}
                patients += cov
        else:
            mine_col = Patient.attending_staff_id if u.role == "clinician" else Patient.assigned_staff_id
            q = q.where(mine_col == me.id) if scope == "mine" else q.where(Patient.department_kind == kind)
            patients = s.execute(q).scalars().all()
        rows = _summaries(s, patients, now, u.role)
        news2_high = sum(1 for r in rows if r["vitals"] and (r["vitals"]["news2"] or 0) >= 5)
        obs_overdue = sum(1 for r in rows if any(a["text"] == "Observations overdue" for a in r["alerts"]))
        for r in rows:
            r["covering"] = r["id"] in covering
            r["chart_access"] = not (u.role == "nurse" and u.position in (None,"staff_nurse") and r["assigned_staff_id"] != u.staff_id)
            if not r["chart_access"]:
                # Unit overview keeps location, assigned nurse and alert severity only.
                r.update(full_name=r["id"], mrn=None, age=None, sex="—", diagnosis="", allergies="", conditions=[],
                         vitals=None, trend=[], blood_type="unknown", pregnancy_status="unknown", gestation_weeks=None,
                         flags={}, alerts=[{"severity":r["severity"],"text":"Contact assigned care team"}] if r["severity"] != "ok" else [])
        rows.sort(key=lambda r: (-SEV.get(r["severity"], 0), r["room"] or "", r["bed"] or ""))
        d = department(s, u.hospital_id, kind)
        st = dept_state(s, d)
        tz = config.TIMEZONE
        day0 = datetime.combine(now.astimezone(tz).date(), datetime.min.time(), tz)
        adm = s.execute(select(func.count()).select_from(Allocation).join(Patient, Patient.id == Allocation.patient_id).where(
            Allocation.hospital_id == u.hospital_id, Allocation.started_at >= day0, Allocation.start_reason.in_(("admission", "transfer_in")),
            Patient.department_kind == kind)).scalar()
        dis = s.execute(select(func.count()).select_from(Allocation).join(Patient, Patient.id == Allocation.patient_id).where(
            Allocation.hospital_id == u.hospital_id, Allocation.ended_at >= day0, Patient.department_kind == kind)).scalar()
        waiting = s.execute(select(func.count()).select_from(Patient).where(Patient.hospital_id == u.hospital_id, Patient.status == "waiting")).scalar()
        hour = now.astimezone(tz).hour
        shift = ("Day", 7, 19) if 7 <= hour < 19 else ("Night", 19, 7)
        return {"me": {"staff_id": me.id if me else None, "name": me.display_name if me else u.display_name, "kind": my_kind},
                "scope": scope, "kind": kind, "shift": {"name": shift[0], "start": f"{shift[1]:02d}:00", "end": f"{shift[2]:02d}:00"},
                "ward": {**st, "admissions_today": adm, "discharges_today": dis, "waiting_ed": waiting,
                         "patients_per_nurse": round(st["occupied"] / st["nurses_on_shift"], 1) if st["nurses_on_shift"] else None},
                "totals": {"patients": len(rows), "meds_due": sum(r["meds"]["due"] for r in rows), "meds_overdue": sum(r["meds"]["overdue"] for r in rows),
                           "news2_high": news2_high,
                           "obs_overdue": obs_overdue,
                           "new_orders": sum(r["orders"]["new"] for r in rows), "results": sum(r["labs"]["unack"] for r in rows)},
                "patients": rows}


@api.get("/patients/{pid}/chart")
def chart(pid: str, u: User = Depends(allow("patient.chart"))):
    now = utcnow()
    with transaction() as s:
        p = _patient(s, pid, u)
        summary = _summaries(s, [p], now, u.role)[0]
        vit = [_vitals_dict(v) for v in s.execute(select(VitalSign).where(VitalSign.patient_id == pid, VitalSign.taken_at >= now - timedelta(hours=48))
                                                  .order_by(VitalSign.taken_at)).scalars()]
        if not vit:
            vit = [_vitals_dict(v) for v in s.execute(select(VitalSign).where(VitalSign.patient_id == pid).order_by(VitalSign.taken_at.desc()).limit(5)).scalars()][::-1]
        orders = [{"id": o.id, "category": o.category, "description": o.description, "status": o.status, "ordered_by": o.ordered_by,
                   "ordered_at": aware(o.ordered_at).isoformat(), "due_at": aware(o.due_at).isoformat() if o.due_at else None,
                   "acknowledged_by": o.acknowledged_by, "completed_by": o.completed_by, "completed_at": aware(o.completed_at).isoformat() if o.completed_at else None}
                  for o in s.execute(select(ClinicalOrder).where(ClinicalOrder.patient_id == pid).order_by(ClinicalOrder.due_at.is_(None), ClinicalOrder.due_at)).scalars()]
        labs = [{"id": l.id, "test": l.test, "value": l.value, "unit": l.unit, "ref_low": l.ref_low, "ref_high": l.ref_high, "flag": l.flag,
                 "resulted_at": aware(l.resulted_at).isoformat(), "acknowledged_by": l.acknowledged_by, "source": l.source}
                for l in s.execute(select(LabResult).where(LabResult.patient_id == pid).order_by(LabResult.resulted_at.desc(), LabResult.test)).scalars()]
        io = s.execute(select(IntakeOutput).where(IntakeOutput.patient_id == pid, IntakeOutput.at >= now - timedelta(hours=24)).order_by(IntakeOutput.at.desc())).scalars().all()
        return {"patient": {**summary, "national_id": p.national_id, "date_of_birth": p.date_of_birth.isoformat() if p.date_of_birth else None,
                            "source": p.source, "admitted_at": aware(p.admitted_at).isoformat() if p.admitted_at else None, "specialty": p.specialty,
                            "id_type": p.id_type, "id_number": p.id_number, "gravida": p.gravida, "para": p.para, "abortions": p.abortions,
                            "breastfeeding": p.breastfeeding, "phone": p.phone, "emergency_contact": p.emergency_contact, "emergency_phone": p.emergency_phone},
                "vitals": vit, "mar": clinical.mar(s, pid, now), "orders": orders, "labs": labs,
                "io": {"entries": [{"id": x.id, "at": aware(x.at).isoformat(), "direction": x.direction, "kind": x.kind, "amount_ml": x.amount_ml,
                                    "recorded_by": x.recorded_by} for x in io],
                       "in_24h": sum(x.amount_ml for x in io if x.direction == "in"), "out_24h": sum(x.amount_ml for x in io if x.direction == "out")}}


class VitalsIn(Strict):
    hr: int | None = Field(default=None, ge=20, le=250)
    sbp: int | None = Field(default=None, ge=40, le=300)
    dbp: int | None = Field(default=None, ge=20, le=200)
    rr: int | None = Field(default=None, ge=4, le=70)
    spo2: int | None = Field(default=None, ge=50, le=100)
    temp: float | None = Field(default=None, ge=30, le=43)
    on_oxygen: bool | None = None
    consciousness: Literal["alert", "confusion", "voice", "pain", "unresponsive"] = "alert"
    pain: int | None = Field(default=None, ge=0, le=10)
    glucose: float | None = Field(default=None, ge=0.5, le=50)


@api.post("/patients/{pid}/vitals")
def record_vitals(pid: str, b: VitalsIn, u: User = Depends(allow("care.vitals"))):
    if b.sbp is not None and b.dbp is not None and b.dbp >= b.sbp:
        fail(422, "Diastolic pressure must be lower than systolic")
    if all(getattr(b, k) is None for k in ("hr", "sbp", "rr", "spo2", "temp", "pain", "glucose")):
        fail(422, "Enter at least one measurement")
    with transaction() as s:
        p = _patient(s, pid, u)
        if p.status not in ("waiting", "admitted"):
            from .tables import Appointment
            if not s.execute(select(Appointment).where(Appointment.patient_id == pid, Appointment.status.in_(("arrived", "in_consultation")))).first():
                fail(409, "Patient is not on this unit or in clinic")
        v = b.model_dump()
        score = clinical.news2(v)
        s.add(VitalSign(patient_id=pid, taken_at=utcnow(), **v, news2=score, recorded_by=u.username, source="charted"))
        audit(s, u, "vitals_recorded", pid, f"NEWS2 {score}")
        return {"news2": score, "risk": clinical.news2_risk(score, clinical.news2_parts(v))}


class DoseIn(Strict):
    scheduled_at: datetime | None = None  # None → PRN dose given now
    action: Literal["given", "held"]
    reason: str = Field(default="", max_length=200)


@api.post("/med-orders/{oid}/doses")
def record_dose(oid: int, b: DoseIn, u: User = Depends(allow("care.mar"))):
    with transaction() as s:
        o = s.get(MedOrder, oid) or fail(404, "Order not found")
        p = _patient(s, o.patient_id, u)
        if o.status != "active" or p.status != "admitted":
            fail(409, "Order is not active")
        if b.action == "held" and not b.reason.strip():
            fail(422, "A reason is required to hold a dose")
        now = utcnow()
        if o.frequency_hours:
            if not b.scheduled_at:
                fail(422, "Scheduled time required")
            t = aware(b.scheduled_at)
            if t not in clinical.slots(o, t - timedelta(minutes=1), t + timedelta(minutes=1)):
                fail(422, "Not a scheduled dose time for this order")
            if t > now + timedelta(minutes=60):
                fail(409, "Dose is not due yet")
            if s.execute(select(MedAdmin).where(MedAdmin.order_id == oid, MedAdmin.scheduled_at == t)).first():
                fail(409, "This dose has already been recorded")
        else:
            last = s.execute(select(func.max(MedAdmin.scheduled_at)).where(MedAdmin.order_id == oid, MedAdmin.action == "given")).scalar()
            if b.action == "given" and last and now - aware(last) < timedelta(hours=1):
                fail(409, "PRN dose already given within the last hour")
            t = now
        s.add(MedAdmin(order_id=oid, scheduled_at=t, action=b.action, reason=b.reason, recorded_at=now, recorded_by=u.username))
        audit(s, u, f"dose_{b.action}", p.id, f"{o.drug} {o.dose} {o.route} @ {t.isoformat()}" + (f" — {b.reason}" if b.reason else ""))
        return {"ok": True}


@api.post("/orders/{oid}/{action}")
def order_action(oid: int, action: Literal["acknowledge", "complete"], u: User = Depends(allow("care.orders"))):
    with transaction() as s:
        o = s.get(ClinicalOrder, oid) or fail(404, "Order not found")
        _patient(s, o.patient_id, u)
        if action == "acknowledge":
            if o.status != "new": fail(409, "Order already acknowledged")
            o.status, o.acknowledged_by = "acknowledged", u.username
        else:
            if o.category != "nursing":
                fail(403, "Diagnostic completion requires an authorized diagnostic workflow; acknowledgment is not a result")
            if o.status not in ("new", "acknowledged"): fail(409, "Order is already closed")
            o.status, o.completed_by, o.completed_at = "completed", u.username, utcnow()
            o.acknowledged_by = o.acknowledged_by or u.username
            plan = s.get(CarePlan, o.care_plan_id) if o.care_plan_id else None
            if o.repeat_hours and plan and plan.status == "active":
                s.add(ClinicalOrder(patient_id=o.patient_id, category="nursing", description=o.description, care_plan_id=o.care_plan_id,
                                    repeat_hours=o.repeat_hours, due_at=utcnow() + timedelta(hours=o.repeat_hours), status="acknowledged",
                                    ordered_by=o.ordered_by, ordered_at=utcnow(), acknowledged_by=o.acknowledged_by))
        audit(s, u, f"order_{action}", o.patient_id, o.description)
        return {"ok": True}


@api.post("/labs/{lid}/acknowledge")
def lab_ack(lid: int, u: User = Depends(allow("care.orders"))):
    with transaction() as s:
        l = s.get(LabResult, lid) or fail(404, "Result not found")
        _patient(s, l.patient_id, u)
        if l.acknowledged_by: fail(409, "Already acknowledged")
        l.acknowledged_by, l.acknowledged_at = u.username, utcnow()
        audit(s, u, "result_acknowledged", l.patient_id, f"{l.test} {l.value} {l.unit} {l.flag}")
        return {"ok": True}


class IOIn(Strict):
    direction: Literal["in", "out"]
    kind: Literal["Oral", "IV fluid", "Enteral feed", "Blood product", "Urine", "Drain", "Emesis", "Stool"]
    amount_ml: int = Field(gt=0, le=5000)


@api.post("/patients/{pid}/io")
def add_io(pid: str, b: IOIn, u: User = Depends(allow("care.io"))):
    with transaction() as s:
        p = _patient(s, pid, u)
        if p.status != "admitted": fail(409, "Patient is not admitted")
        s.add(IntakeOutput(patient_id=pid, at=utcnow(), direction=b.direction, kind=b.kind, amount_ml=b.amount_ml, recorded_by=u.username))
        audit(s, u, "io_recorded", pid, f"{b.direction} {b.kind} {b.amount_ml} mL")
        return {"ok": True}


class MedOrderIn(Strict):
    drug: str = Field(min_length=2, max_length=100)
    dose: str = Field(min_length=1, max_length=60)
    route: Literal["PO", "IV", "SC", "IM", "NEB", "INH", "TOP", "PR", "SL"]
    frequency_hours: Literal[4, 6, 8, 12, 24] | None = None
    indication: str = Field(default="", max_length=120)
    pregnancy_override_reason: str | None = Field(default=None, max_length=300)


@api.post("/patients/{pid}/med-orders")
def add_med_order(pid: str, b: MedOrderIn, u: User = Depends(allow("order.medication"))):
    with transaction() as s:
        p = _patient(s, pid, u)
        if p.status != "admitted": fail(409, "Patient is not admitted")
        allergy = [a.strip().lower() for a in (p.allergies or "").split(",") if a.strip() and a.strip() != "NKDA"]
        if any(a and (a in b.drug.lower() or b.drug.lower() in a) for a in allergy):
            fail(409, f"Allergy recorded: {p.allergies}")
        if (warn := clinical.pregnancy_conflict(b.drug, p)):
            if not b.pregnancy_override_reason or len(b.pregnancy_override_reason.strip()) < 10:
                fail(409, f"Pregnancy: {warn}. To prescribe anyway, document why the benefit outweighs the risk.")
            audit(s, u, "pregnancy_override", pid, f"{b.drug}: {b.pregnancy_override_reason.strip()}")
        s.add(MedOrder(patient_id=pid, drug=b.drug, dose=b.dose, route=b.route, frequency_hours=b.frequency_hours, indication=b.indication,
                       start_at=utcnow() - timedelta(minutes=1), status="active", ordered_by=u.username, source="ordered"))
        audit(s, u, "med_ordered", pid, f"{b.drug} {b.dose} {b.route} q{b.frequency_hours or 'PRN'}")
        return {"ok": True}


@api.post("/med-orders/{oid}/stop")
def stop_med(oid: int, u: User = Depends(allow("order.medication"))):
    with transaction() as s:
        o = s.get(MedOrder, oid) or fail(404, "Order not found")
        _patient(s, o.patient_id, u)
        if o.status != "active": fail(409, "Order already stopped")
        o.status = "stopped"
        audit(s, u, "med_stopped", o.patient_id, o.drug)
        return {"ok": True}


class OrderIn(Strict):
    category: Literal["lab", "imaging", "nursing"]
    description: str = Field(min_length=3, max_length=200)
    due_in_minutes: int = Field(default=60, ge=0, le=7 * 24 * 60)


@api.post("/patients/{pid}/orders")
def add_order(pid: str, b: OrderIn, u: User = Depends(allow("order.clinical"))):
    with transaction() as s:
        p = _patient(s, pid, u)
        if p.status not in ("waiting", "admitted"): fail(409, "Patient is not on this unit")
        now = utcnow()
        s.add(ClinicalOrder(patient_id=pid, category=b.category, description=b.description, due_at=now + timedelta(minutes=b.due_in_minutes),
                            status="new", ordered_by=u.username, ordered_at=now))
        audit(s, u, "order_placed", pid, f"{b.category}: {b.description}")
        return {"ok": True}


@api.post("/patients/{pid}/assign-me")
def assign_me(pid: str, u: User = Depends(allow("care.assign_self"))):
    with transaction() as s:
        p = s.get(Patient, pid) or fail(404, "Patient not found")
        patient_scope(s,u,p)
        lock_hospitals(s,p.hospital_id)
        s.refresh(p)
        patient_scope(s,u,p)
        me = _me(s, u)
        if not me: fail(409, "Your account is not linked to a roster entry")
        if p.status != "admitted": fail(409, "Patient is not admitted")
        if s.get(Department, me.department_id).kind != p.department_kind: fail(409, "Patient is on a different unit")
        if p.assigned_staff_id not in (None, me.id):
            fail(409, "Existing care assignment must be changed by authorized nursing leadership")
        p.assigned_staff_id = me.id
        audit(s, u, "patient_assigned", pid, me.display_name)
        return {"ok": True}


# ------------------------------------------------------------------ progress notes & care-team messages
INCIDENTS = ["fall", "medication_error", "near_miss", "pressure_injury", "aggression", "equipment_failure", "iv_complication", "other"]


NOTE_FORMATS = {"narrative": ("N",), "soap": ("S", "O", "A", "P"), "soapi": ("S", "O", "A", "P", "I"), "dar": ("D", "A", "R"), "pie": ("P", "I", "E")}


class NoteIn(Strict):
    format: Literal["narrative", "soap", "soapi", "dar", "pie"] = "narrative"
    sections: dict[str, str]
    incident: bool = False
    incident_type: Literal["", "fall", "medication_error", "near_miss", "pressure_injury", "aggression", "equipment_failure", "iv_complication", "other"] = ""
    amends_id: int | None = None


def _author(s, u: User):
    me = _me(s, u)
    return (me.display_name, me.job_title or "") if me else (u.display_name, "")


@api.get("/patients/{pid}/notes")
def notes(pid: str, u: User = Depends(allow("care.notes"))):
    with transaction() as s:
        _patient(s, pid, u)
        rows = s.execute(select(ProgressNote).where(ProgressNote.patient_id == pid).order_by(ProgressNote.created_at.desc())).scalars().all()
        return [{"id": n.id, "discipline": n.discipline, "format": n.format, "author": n.author, "author_name": n.author_name, "author_title": n.author_title,
                 "created_at": aware(n.created_at).isoformat(), "sections": n.sections, "incident": n.incident, "incident_type": n.incident_type,
                 "amends_id": n.amends_id} for n in rows]


@api.post("/patients/{pid}/notes")
def add_note(pid: str, b: NoteIn, u: User = Depends(allow("care.notes"))):
    disc = _discipline(u.role)
    keys = NOTE_FORMATS[b.format]
    sec = {k: (b.sections.get(k) or "").strip()[:6000] for k in keys}
    if not any(sec.values()):
        fail(422, "Write the note")
    if b.format == "narrative" and len(sec["N"]) < 5:
        fail(422, "Write the note")
    if b.incident and not b.incident_type:
        fail(422, "Choose the type of incident")
    with transaction() as s:
        p = _patient(s, pid, u)
        if b.amends_id is not None:
            old = s.get(ProgressNote, b.amends_id)
            if not old or old.patient_id != pid or old.author != u.username:
                fail(422, "You can only amend your own notes on this patient")
        name, title_ = _author(s, u)
        n = ProgressNote(patient_id=pid, discipline=disc, format=b.format, author=u.username, author_name=name, author_title=title_, created_at=utcnow(),
                         sections=sec, incident=b.incident, incident_type=b.incident_type, amends_id=b.amends_id)
        s.add(n); s.flush()
        audit(s, u, "incident_reported" if b.incident else "progress_note", pid, b.incident_type or disc)
        return {"id": n.id}


class MsgIn(Strict):
    body: str = Field(min_length=2, max_length=2000)
    to_role: Literal["nursing", "physician", "all"] | None = None
    priority: Literal["routine", "urgent"] = "routine"
    reply_to: int | None = None


def _msg_dict(m: CareMessage) -> dict:
    return {"id": m.id, "author": m.author, "author_name": m.author_name, "author_role": m.author_role, "to_role": m.to_role, "priority": m.priority,
            "body": m.body, "created_at": aware(m.created_at).isoformat(), "reply_to": m.reply_to, "acknowledged_by": m.acknowledged_by,
            "acknowledged_at": aware(m.acknowledged_at).isoformat() if m.acknowledged_at else None}


@api.get("/patients/{pid}/messages")
def messages(pid: str, u: User = Depends(allow("care.messages"))):
    with transaction() as s:
        _patient(s, pid, u)
        return [_msg_dict(m) for m in s.execute(select(CareMessage).where(CareMessage.patient_id == pid).order_by(CareMessage.created_at)).scalars()]


@api.post("/patients/{pid}/messages")
def send_message(pid: str, b: MsgIn, u: User = Depends(allow("care.messages"))):
    disc = _discipline(u.role)
    with transaction() as s:
        _patient(s, pid, u)
        if b.reply_to is not None:
            r = s.get(CareMessage, b.reply_to)
            if not r or r.patient_id != pid:
                fail(422, "Reply to a message on this patient")
        name, _ = _author(s, u)
        m = CareMessage(patient_id=pid, author=u.username, author_name=name, author_role=disc,
                        to_role=b.to_role or ("physician" if disc == "nursing" else "nursing"), priority=b.priority, body=b.body.strip(),
                        created_at=utcnow(), reply_to=b.reply_to)
        s.add(m); s.flush()
        audit(s, u, "care_message", pid, f"{m.priority} → {m.to_role}")
        return _msg_dict(m)


@api.post("/messages/{mid}/acknowledge")
def ack_message(mid: int, u: User = Depends(allow("care.messages"))):
    with transaction() as s:
        m = s.get(CareMessage, mid) or fail(404, "Message not found")
        _patient(s, m.patient_id, u)
        if m.author_role == _discipline(u.role) or m.to_role not in (_discipline(u.role), "all"):
            fail(403, "This message is addressed to the other discipline")
        if m.acknowledged_at:
            fail(409, f"Already acknowledged by {m.acknowledged_by}")
        name, _ = _author(s, u)
        m.acknowledged_by, m.acknowledged_at = name, utcnow()
        return _msg_dict(m)


# ------------------------------------------------------------------ care plans (physician → nursing)
class InstructionIn(Strict):
    text: str = Field(min_length=3, max_length=200)
    every_hours: Literal[1, 2, 4, 6, 8, 12, 24] | None = None


class CarePlanIn(Strict):
    problem: str = Field(min_length=3, max_length=200)
    goal: str = Field(default="", max_length=300)
    instructions: list[InstructionIn] = Field(min_length=1, max_length=12)


def _plan_dict(s, c: CarePlan) -> dict:
    tasks = s.execute(select(ClinicalOrder).where(ClinicalOrder.care_plan_id == c.id).order_by(ClinicalOrder.ordered_at.desc())).scalars().all()
    latest = {}
    for t in tasks:
        latest.setdefault(t.description, t)
    return {"id": c.id, "problem": c.problem, "goal": c.goal, "status": c.status, "created_by": c.created_by_name,
            "created_at": aware(c.created_at).isoformat(), "resolved_at": aware(c.resolved_at).isoformat() if c.resolved_at else None,
            "instructions": [{**i, "task": ({"id": latest[i["text"]].id, "status": latest[i["text"]].status,
                                             "due_at": aware(latest[i["text"]].due_at).isoformat() if latest[i["text"]].due_at else None,
                                             "completed_by": latest[i["text"]].completed_by,
                                             "completed_at": aware(latest[i["text"]].completed_at).isoformat() if latest[i["text"]].completed_at else None}
                                            if i["text"] in latest else None),
                              "done_count": sum(1 for t in tasks if t.description == i["text"] and t.status == "completed")} for i in c.instructions]}


@api.get("/patients/{pid}/care-plans")
def care_plans(pid: str, u: User = Depends(allow("careplan.read"))):
    with transaction() as s:
        _patient(s, pid, u)
        return [_plan_dict(s, c) for c in s.execute(select(CarePlan).where(CarePlan.patient_id == pid).order_by(CarePlan.status, CarePlan.created_at.desc())).scalars()]


@api.post("/patients/{pid}/care-plans")
def add_care_plan(pid: str, b: CarePlanIn, u: User = Depends(allow("careplan.write"))):
    with transaction() as s:
        p = _patient(s, pid, u)
        if p.status != "admitted":
            fail(409, "Care plans are for admitted patients")
        name, _ = _author(s, u)
        now = utcnow()
        c = CarePlan(patient_id=pid, problem=b.problem.strip(), goal=b.goal.strip(), instructions=[i.model_dump() for i in b.instructions],
                     status="active", created_by=u.username, created_by_name=name, created_at=now)
        s.add(c); s.flush()
        for i in b.instructions:
            s.add(ClinicalOrder(patient_id=pid, category="nursing", description=i.text.strip(), care_plan_id=c.id, repeat_hours=i.every_hours,
                                due_at=now + timedelta(minutes=30), status="new", ordered_by=u.username, ordered_at=now))
        audit(s, u, "care_plan", pid, b.problem)
        return _plan_dict(s, c)


@api.post("/care-plans/{cid}/resolve")
def resolve_care_plan(cid: int, u: User = Depends(allow("careplan.write"))):
    with transaction() as s:
        c = s.get(CarePlan, cid) or fail(404, "Care plan not found")
        _patient(s, c.patient_id, u)
        if c.status != "active":
            fail(409, "Already resolved")
        c.status, c.resolved_at = "resolved", utcnow()
        for t in s.execute(select(ClinicalOrder).where(ClinicalOrder.care_plan_id == c.id, ClinicalOrder.status.in_(("new", "acknowledged")))).scalars():
            t.status, t.completed_by, t.completed_at = "cancelled", u.username, utcnow()
        audit(s, u, "care_plan_resolved", c.patient_id, c.problem)
        return _plan_dict(s, c)
