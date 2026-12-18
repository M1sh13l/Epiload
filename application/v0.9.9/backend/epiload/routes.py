"""HTTP API. Every handler opens exactly one database transaction and commits before responding."""
from typing import Literal
from datetime import date
from fastapi import APIRouter, Depends, Request, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, func, or_, case
from . import config, workflow, forecasting, scheduler, staffing, ed_encounters
from .db import transaction, utcnow, aware, today, lock_hospitals
from .security import (User, current_user, current_user_any, require, clinical_scope, resource_scope, fail, login as do_login,
                       client_ip, hash_password, verify_password, password_problem, digest, user_dict, staff_matches, patient_scope, restricted_unit, _resolve)
from .permissions import allow, can, need
from .access_policy import chart_scope, patient_summary, audit_summary
from .tables import (Hospital, Department, Room, Bed, Staff, Ventilator, Ambulance, Capability, Route, Account, AuthSession,
                     Patient, Assessment, Allocation, Transfer, Alert, Audit, Setting, Snapshot, Meta, ForecastRun, VitalSign)
from .inventory import hospital_summary, dept_state, department, audit, setting, touch
from .seed import estimated_minutes
from .frozen_models import MODEL_INFO, verify_artifacts, triage_health

api = APIRouter(prefix="/api")
Specialty = Literal["general_medicine", "general_surgery", "respiratory", "critical_care", "cardiology", "neurology", "trauma"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ------------------------------------------------------------------ auth
class LoginIn(Strict):
    username: str = Field(max_length=60)
    password: str = Field(max_length=200)


@api.post("/auth/login")
def auth_login(b: LoginIn, request: Request):
    r = do_login(b.username, b.password, client_ip(request))
    from .permissions import persona, perms_for
    pu = User(**{k: r["user"].get(k) for k in ("username", "display_name", "role", "hospital_id", "must_change_password", "staff_id", "position", "department_id")})
    r["user"] = {**r["user"], "persona": persona(pu), "permissions": sorted(perms_for(pu))}
    with transaction() as s:
        audit(s, r["user"]["username"], "signed_in", r["user"]["username"], hospital_id=r["user"]["hospital_id"])
    return r


@api.post("/auth/logout")
def auth_logout(request: Request, u: User = Depends(current_user_any)):
    with transaction() as s:
        row = s.get(AuthSession, digest(request.headers["authorization"][7:]))
        if row:
            s.delete(row)
    return {"ok": True}


@api.post("/auth/activity")
def auth_activity(request: Request):
    # Only explicit client interaction refreshes the inactivity deadline; ordinary polls do not.
    _resolve(request.headers.get("authorization"), touch=True)
    return {"ok": True}


@api.get("/auth/me")
def auth_me(u: User = Depends(current_user_any)):
    from .permissions import persona, perms_for
    return {**u.__dict__, "persona": persona(u), "permissions": sorted(perms_for(u))}


class PwIn(Strict):
    current_password: str = Field(max_length=200)
    new_password: str = Field(max_length=200)


@api.post("/auth/change-password")
def change_password(b: PwIn, request: Request, u: User = Depends(current_user_any)):
    with transaction() as s:
        a = s.get(Account, u.username)
        if not verify_password(b.current_password, a.password_hash):
            fail(403, "Current password is incorrect")
        if (p := password_problem(b.new_password)) or b.new_password == b.current_password:
            fail(422, p or "Choose a different password")
        a.password_hash, a.must_change_password = hash_password(b.new_password), False
        keep = digest(request.headers["authorization"][7:])
        for row in s.execute(select(AuthSession).where(AuthSession.username == u.username, AuthSession.token_hash != keep)).scalars():
            s.delete(row)  # sign out other sessions
        audit(s, u, "password_changed", u.username)
    return {"ok": True}


# ------------------------------------------------------------------ platform info
@api.get("/health")
def health():
    with transaction() as s:
        s.execute(select(func.count()).select_from(Hospital)).scalar()
    return {"status": "ok", "version": config.VERSION, "database": "sqlite" if config.DATABASE_URL.startswith("sqlite") else "postgresql",
            "triage_artifacts": triage_health()["status"], "synthetic_operations": True, "clinical_use": False}


@api.get("/model-info")
def model_info(u: User = Depends(allow("admin.system"))):
    return {**MODEL_INFO, "artifacts": verify_artifacts()}


# ------------------------------------------------------------------ network & hospitals
def _alert_dict(a: Alert):
    return {"id": a.id, "hospital_id": a.hospital_id, "kind": a.kind, "level": a.level, "basis": a.basis, "message": a.message,
            "opened_at": aware(a.opened_at).isoformat(), "escalated_at": aware(a.escalated_at).isoformat(),
            "last_seen_at": aware(a.last_seen_at).isoformat(), "closed_at": aware(a.closed_at).isoformat() if a.closed_at else None,
            "notifications": a.notifications, "acknowledged_by": a.acknowledged_by}


@api.get("/network")
def network(u: User = Depends(current_user)):
    """Aggregate synthetic capacity for every hospital (no patient-level data)."""
    with transaction() as s:
        out = []
        q = select(Hospital).order_by(Hospital.id)
        if u.hospital_id:  # hospital staff never see other hospitals' data
            q = q.where(Hospital.id == u.hospital_id)
        for h in s.execute(q).scalars():
            if not h.active and u.role != "admin":
                continue
            d = hospital_summary(s, h)
            d["forecast"] = {k: {x: v for x, v in forecasting.usable(s, h.id, k).items() if x in ("status", "peak", "max_daily", "computed_at", "reason")}
                             for k in ("general", "icu")}
            d["alerts"] = [_alert_dict(a) for a in s.execute(select(Alert).where(Alert.hospital_id == h.id, Alert.closed_at.is_(None))).scalars()]
            out.append(d)
        meta = {m.key: m.value for m in s.execute(select(Meta)).scalars()}
        return {"today": today().isoformat(), "hospitals": out, "seed_scenario": meta.get("seed_scenario"),
                "scheduler": scheduler.STATUS, "user": u.__dict__, "hosted_demo": config.HOSTED_DEMO}


@api.get("/hospitals/{hid}/layout")
def layout(hid: str, u: User = Depends(current_user)):
    show_patients = can(u, "hospital.layout") and u.hospital_id == hid
    if not show_patients and u.role != "admin":
        fail(403, "Bed-level layout is limited to your own hospital")
    with transaction() as s:
        deps = []
        for d in s.execute(select(Department).where(Department.hospital_id == hid).order_by(Department.kind)).scalars():
            rooms = []
            for r in s.execute(select(Room).where(Room.department_id == d.id).order_by(Room.id)).scalars():
                beds = s.execute(select(Bed).where(Bed.room_id == r.id).order_by(Bed.id)).scalars().all()
                rooms.append({"id": r.id, "label": r.label, "isolation": r.isolation,
                              "beds": [{"id": b.id, "label": b.label, "status": b.status, "unavailable_reason": b.unavailable_reason,
                                        "patient_id": None} for b in beds]})
            deps.append({**dept_state(s, d), "rooms": rooms})
        return deps


def _hospital_or_404(s, hid):
    h = s.get(Hospital, hid)
    if not h:
        fail(404, "Hospital not found")
    return h


class RoomIn(Strict):
    kind: Literal["general", "icu"]
    label: str = Field(min_length=1, max_length=40)
    beds: int = Field(ge=1, le=12)
    isolation: bool = False


@api.post("/hospitals/{hid}/rooms")
def add_room(hid: str, b: RoomIn, u: User = Depends(current_user)):
    resource_scope(u, hid)
    with transaction() as s:
        _hospital_or_404(s, hid); lock_hospitals(s, hid)
        d = department(s, hid, b.kind)
        if s.execute(select(Room).where(Room.department_id == d.id, Room.label == b.label)).first():
            fail(409, "A room with this label already exists in the department")
        r = Room(department_id=d.id, label=b.label, isolation=b.isolation and b.kind == "icu")
        s.add(r); s.flush()
        for i in range(b.beds):
            s.add(Bed(room_id=r.id, label=f"{b.label}-{i + 1}" if b.beds > 1 else b.label, status="available"))
        touch(s, hid, b.kind)
        audit(s, u, "room_added", f"{hid}/{b.label}", f"{b.beds} beds", hospital_id=hid)
        return {"id": r.id}


class BedPatch(Strict):
    status: Literal["available", "out_of_service"]


@api.patch("/beds/{bed_id}")
def patch_bed(bed_id: int, b: BedPatch, u: User = Depends(current_user)):
    with transaction() as s:
        bed = s.get(Bed, bed_id) or fail(404, "Bed not found")
        d = s.get(Department, s.get(Room, bed.room_id).department_id)
        resource_scope(u, d.hospital_id, "beds.status"); lock_hospitals(s, d.hospital_id); s.refresh(bed)
        if bed.status not in ("available", "out_of_service"):
            fail(409, "Occupied or reserved beds cannot be changed")
        if bed.unavailable_reason == "cleaning":
            fail(409, "Use the bed-ready confirmation after cleaning")
        bed.status = b.status
        bed.unavailable_reason = None if b.status == "available" else (bed.unavailable_reason or "maintenance")
        touch(s, d.hospital_id, d.kind)
        audit(s, u, "bed_status", bed.label, b.status, hospital_id=d.hospital_id)
        return {"ok": True}


@api.get("/hospitals/{hid}/staff")
def staff_list(hid: str, u: User = Depends(current_user)):
    if u.role != "admin" and (u.hospital_id != hid or not any(can(u, p) for p in ("resources.manage", "staff.manage.unit", "staff.manage.nursing", "staff.manage.hospital"))):
        fail(403, "Not permitted")
    with transaction() as s:
        kinds = {d.id: d.kind for d in s.execute(select(Department).where(Department.hospital_id == hid)).scalars()}
        q = select(Staff).where(Staff.hospital_id == hid)
        if u.role == "nurse":
            q = q.where(Staff.role == "nurse")
            if not can(u, "staff.manage.nursing"):
                q = q.where(Staff.department_id == u.department_id)
        return [{"id": x.id, "code": x.code, "display_name": x.display_name, "role": x.role, "department": kinds.get(x.department_id),
                 "on_shift": x.on_shift, "active": x.active, "employee_no": x.employee_no, "job_title": x.job_title, "email": x.email if u.role in ("admin", "manager") else None,
                 "phone": x.phone if u.role in ("admin", "manager") else None, "nationality": x.nationality if u.role in ("admin", "manager") else None, "position": x.position,
                 "license_expiry": x.license_expiry.isoformat() if x.license_expiry else None}
                for x in s.execute(q.order_by(Staff.department_id, Staff.role, Staff.code)).scalars()]


class StaffIn(Strict):
    display_name: str = Field(min_length=2, max_length=100)
    role: Literal["nurse", "physician", "respiratory_therapist", "other"]
    department: Literal["general", "icu"] | None = None
    on_shift: bool = False
    employee_no: str | None = Field(default=None, pattern=r"^[A-Za-z0-9-]{3,20}$")
    email: str | None = Field(default=None, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=120)
    phone: str | None = Field(default=None, max_length=30)
    job_title: str | None = Field(default=None, max_length=60)


@api.post("/hospitals/{hid}/staff")
def staff_add(hid: str, b: StaffIn, u: User = Depends(current_user)):
    resource_scope(u, hid)
    with transaction() as s:
        _hospital_or_404(s, hid); lock_hospitals(s, hid)
        d = department(s, hid, b.department) if b.department else None
        n = s.execute(select(func.count()).select_from(Staff).where(Staff.hospital_id == hid)).scalar() + 1
        if b.employee_no and s.execute(select(Staff).where(func.lower(Staff.employee_no) == b.employee_no.lower())).first():
            fail(409, "That employee number is already in use")
        x = Staff(hospital_id=hid, department_id=d.id if d else None, code=f"{hid}-S{n:04}-{secrets_hex()}", display_name=b.display_name.strip(),
                  role=b.role, on_shift=b.on_shift, employee_no=b.employee_no, email=b.email.lower() if b.email else None, phone=b.phone,
                  job_title=b.job_title, certifications=[])
        s.add(x); s.flush()
        if d and b.role == "nurse":
            staffing.roster_for_new(s, x)
        if d:
            touch(s, hid, d.kind)
        audit(s, u, "staff_added", x.code, b.role, hospital_id=hid)
        return {"ok": True}


def secrets_hex():
    import secrets
    return secrets.token_hex(2)


class StaffPatch(Strict):
    on_shift: bool | None = None
    active: bool | None = None
    department: Literal["general", "icu"] | None = None


@api.patch("/staff/{sid}")
def staff_patch(sid: int, b: StaffPatch, u: User = Depends(current_user)):
    with transaction() as s:
        x = s.get(Staff, sid) or fail(404, "Staff member not found")
        resource_scope(u, x.hospital_id); lock_hospitals(s, x.hospital_id)
        before = x.department_id
        if b.department is not None:
            x.department_id = department(s, x.hospital_id, b.department).id
            if x.department_id != before:
                staffing.move_unit(s, x)
        if b.on_shift is not None:
            x.on_shift = b.on_shift
        if b.active is not None:
            x.active = b.active
            if not b.active:
                x.on_shift = False
                staffing.release_oncall(s, x)
        touch(s, x.hospital_id)  # staffed capacity may change in either department
        audit(s, u, "staff_updated", x.code, b.model_dump(exclude_none=True), hospital_id=x.hospital_id)
        return {"ok": True, "moved": before != x.department_id}


class ShiftIn(Strict):
    kind: Literal["general", "icu"]
    nurses_on_shift: int = Field(ge=0, le=5000)


@api.post("/hospitals/{hid}/shift")
def set_shift(hid: str, b: ShiftIn, u: User = Depends(current_user)):
    """Set how many of the department's active nurses are on shift (fills/clears by roster order)."""
    resource_scope(u, hid)
    with transaction() as s:
        lock_hospitals(s, hid)
        d = department(s, hid, b.kind)
        nurses = s.execute(select(Staff).where(Staff.department_id == d.id, Staff.role == "nurse", Staff.active.is_(True)).order_by(Staff.code)).scalars().all()
        if b.nurses_on_shift > len(nurses):
            fail(422, f"Only {len(nurses)} active nurses are on this department's roster; add staff first")
        for i, n in enumerate(nurses):
            n.on_shift = i < b.nurses_on_shift
        touch(s, hid, b.kind)
        audit(s, u, "shift_set", f"{hid}/{b.kind}", b.nurses_on_shift, hospital_id=hid)
        return dept_state(s, d)


@api.get("/hospitals/{hid}/equipment")
def equipment(hid: str, u: User = Depends(current_user)):
    if u.role != "admin" and (u.hospital_id != hid or not any(can(u, p) for p in ("resources.manage", "hospital.layout", "fleet.status"))):
        fail(403, "Not permitted")
    with transaction() as s:
        vents = [{"id": v.id, "code": v.code, "status": v.status, "in_use": bool(v.patient_id), "reserved": bool(v.reserved_transfer_id),
                  "patient_id": None}
                 for v in s.execute(select(Ventilator).where(Ventilator.hospital_id == hid).order_by(Ventilator.code)).scalars()]
        ambs = [{"id": a.id, "call_sign": a.call_sign, "status": a.status, "advanced": a.advanced, "vent_capable": a.vent_capable,
                 "isolation_capable": a.isolation_capable}
                for a in s.execute(select(Ambulance).where(Ambulance.hospital_id == hid).order_by(Ambulance.id)).scalars()]
        caps = sorted(s.execute(select(Capability.specialty).where(Capability.hospital_id == hid)).scalars())
        return {"ventilators": vents, "ambulances": ambs, "specialties": caps}


class VentIn(Strict):
    count: int = Field(ge=1, le=50)


@api.post("/hospitals/{hid}/ventilators")
def vent_add(hid: str, b: VentIn, u: User = Depends(current_user)):
    resource_scope(u, hid)
    with transaction() as s:
        _hospital_or_404(s, hid); lock_hospitals(s, hid)
        n = s.execute(select(func.count()).select_from(Ventilator).where(Ventilator.hospital_id == hid)).scalar()
        for i in range(b.count):
            s.add(Ventilator(hospital_id=hid, code=f"{hid}-VENT-{n + i + 1:02}-{secrets_hex()}", status="operational"))
        audit(s, u, "ventilators_added", hid, b.count, hospital_id=hid)
        return {"ok": True}


class StatusIn(Strict):
    status: str


@api.patch("/ventilators/{vid}")
def vent_patch(vid: int, b: StatusIn, u: User = Depends(current_user)):
    with transaction() as s:
        v = s.get(Ventilator, vid) or fail(404, "Ventilator not found")
        resource_scope(u, v.hospital_id); lock_hospitals(s, v.hospital_id); s.refresh(v)
        if b.status not in ("operational", "maintenance"):
            fail(422, "Status must be operational or maintenance")
        if v.patient_id or v.reserved_transfer_id:
            fail(409, "A ventilator in use or reserved cannot be taken out of service")
        v.status = b.status
        audit(s, u, "ventilator_status", v.code, b.status, hospital_id=v.hospital_id)
        return {"ok": True}


class AmbIn(Strict):
    call_sign: str = Field(min_length=2, max_length=40)
    advanced: bool = False
    vent_capable: bool = False
    isolation_capable: bool = False


@api.post("/hospitals/{hid}/ambulances")
def amb_add(hid: str, b: AmbIn, u: User = Depends(current_user)):
    resource_scope(u, hid)
    with transaction() as s:
        _hospital_or_404(s, hid)
        aid = f"{hid}-{b.call_sign.upper().replace(' ', '')}"
        if s.get(Ambulance, aid):
            fail(409, "Call sign already exists")
        s.add(Ambulance(id=aid, hospital_id=hid, call_sign=b.call_sign, advanced=b.advanced, vent_capable=b.vent_capable,
                        isolation_capable=b.isolation_capable, status="available"))
        audit(s, u, "ambulance_added", aid, hospital_id=hid)
        return {"id": aid}


@api.patch("/ambulances/{aid}")
def amb_patch(aid: str, b: StatusIn, u: User = Depends(current_user)):
    with transaction() as s:
        a = s.get(Ambulance, aid) or fail(404, "Ambulance not found")
        resource_scope(u, a.hospital_id, "fleet.status"); lock_hospitals(s, a.hospital_id); s.refresh(a)
        if b.status not in ("available", "out_of_service") or a.status not in ("available", "out_of_service"):
            fail(409, "Only an idle ambulance can be set available or out of service")
        a.status = b.status
        audit(s, u, "ambulance_status", aid, b.status, hospital_id=a.hospital_id)
        return {"ok": True}


class CapsIn(Strict):
    specialties: list[Specialty]


@api.put("/hospitals/{hid}/capabilities")
def caps_put(hid: str, b: CapsIn, u: User = Depends(current_user)):
    resource_scope(u, hid)
    with transaction() as s:
        _hospital_or_404(s, hid)
        for c in s.execute(select(Capability).where(Capability.hospital_id == hid)).scalars():
            s.delete(c)
        s.flush()
        for sp in sorted(set(b.specialties)):
            s.add(Capability(hospital_id=hid, specialty=sp))
        audit(s, u, "capabilities_set", hid, ",".join(sorted(set(b.specialties))), hospital_id=hid)
        return {"ok": True}


@api.post("/hospitals/{hid}/verify-capacity")
def verify_capacity(hid: str, u: User = Depends(current_user)):
    resource_scope(u, hid)
    with transaction() as s:
        _hospital_or_404(s, hid); lock_hospitals(s, hid)
        touch(s, hid)
        audit(s, u, "capacity_verified", hid, "Counts confirmed unchanged", hospital_id=hid)
        return {"ok": True}


# ------------------------------------------------------------------ patients
class PatientIn(Strict):
    full_name: str = Field(min_length=3, max_length=120)
    id_type: Literal["national_id", "iqama", "gcc_id", "passport", "unidentified"] | None = None
    id_number: str | None = Field(default=None, max_length=20)
    national_id: str | None = Field(default=None, max_length=20)  # legacy alias of id_number
    nationality: str | None = Field(default=None, max_length=40)
    date_of_birth: date
    sex: Literal["Female", "Male"]
    phone: str | None = Field(default=None, max_length=20)
    emergency_contact: str | None = Field(default=None, max_length=120)
    emergency_phone: str | None = Field(default=None, max_length=20)
    blood_type: Literal["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-", "unknown"] = "unknown"
    pregnancy_status: Literal["not_applicable", "not_pregnant", "pregnant", "unknown", "postpartum"] | None = None
    gestation_weeks: int | None = Field(default=None, ge=1, le=44)
    gravida: int | None = Field(default=None, ge=0, le=20)
    para: int | None = Field(default=None, ge=0, le=20)
    abortions: int | None = Field(default=None, ge=0, le=20)
    breastfeeding: bool = False
    allergies: str = Field(default="", max_length=300)
    encounter: Literal["emergency", "clinic"] = "emergency"  # clinic: registered for an outpatient appointment, no ED encounter


def _patient(s, pid, u) -> Patient:
    p = s.get(Patient, pid) or fail(404, "Patient not found")
    if u.role in ("nurse", "clinician"):
        chart_scope(s,u,p)
    else:
        patient_scope(s,u,p)
    return p


def _patient_row(s, p: Patient, u: User, full=False):
    a = workflow.latest_assessment(s, p.id)
    t = workflow.active_transfer(s, p.id)
    bed = s.execute(select(Bed).where(Bed.patient_id == p.id, Bed.status == "occupied")).scalar_one_or_none()
    row = {"id": p.id, "mrn": p.mrn, "full_name": p.full_name, "national_id": p.national_id, "diagnosis": p.diagnosis,
           "id_type": p.id_type, "id_number": p.id_number, "blood_type": p.blood_type, "pregnancy_status": p.pregnancy_status,
           "gestation_weeks": p.gestation_weeks, "clearance_block": workflow.clearance_problem(s, p),
           "allergies": p.allergies, "fall_risk": p.fall_risk, "conditions": p.conditions, "age": p.age, "sex": p.sex, "status": p.status, "department_kind": p.department_kind,
           "specialty": p.specialty, "needs_vent": p.needs_vent, "needs_isolation": p.needs_isolation, "needs_advanced": p.needs_advanced,
           "seed_census": p.seed_census, "created_at": aware(p.created_at).isoformat(),
           "admitted_at": aware(p.admitted_at).isoformat() if p.admitted_at else None,
           "bed": bed.label if bed else None,
           "suggested_level": a.result.get("suggested_level") if a else None,
           "review_action": a.result["screen"]["action"] if a else None,
           "safety_level": workflow.safety_level(a.result) if a and not a.review else None,
           "assessment_id": a.id if a else None, "assessment_seq": a.seq if a else 0,
           "confirmed_level": a.review["confirmed_level"] if a and a.review else None,
           "awaiting_confirmation": bool(a and not a.review),
           "cleared": workflow.is_cleared(s, p),
           "transfer": {"id": t.id, "state": t.state, "destination": t.destination, "origin": t.origin} if t else None}
    row["ed_encounter"] = ed_encounters.describe(s,ed_encounters.active(s,p.id))
    if u.role == "nurse" and u.position in (None,"staff_nurse") and p.status == "admitted" and p.assigned_staff_id != u.staff_id:
        row = patient_summary(row, u, p, restricted=True)
        row["chart_access"] = False
    else:
        row["chart_access"] = True
    return patient_summary(row, u, p)


@api.get("/patients")
def patients(u: User = Depends(allow("patient.list")), status: str | None = None, q: str | None = None,
             include_census: bool = False, limit: int = Query(200, le=1000), scope: Literal["mine","unit"] = "mine"):
    with transaction() as s:
        stmt = select(Patient).where(Patient.hospital_id == u.hospital_id)
        kind=restricted_unit(s,u)
        if kind:
            stmt=stmt.where(or_(Patient.status!="admitted",Patient.department_kind==kind))
        if u.role=="nurse" and (u.position or "staff_nurse")=="staff_nurse" and scope=="mine":
            stmt=stmt.where(or_(Patient.status!="admitted",Patient.assigned_staff_id==u.staff_id))
        if status == "all":
            pass
        elif status:
            stmt = stmt.where(Patient.status == status)
        else:
            stmt = stmt.where(Patient.status != "discharged")
        if not include_census:
            stmt = stmt.where(Patient.seed_census.is_(False))
        if q:
            fields = [Patient.id, Patient.mrn]
            if u.role in ("nurse", "clinician"):
                fields += [Patient.full_name, Patient.national_id, Patient.id_number]
            stmt = stmt.where(or_(*(f.ilike(f"%{q}%") for f in fields)))
        total = s.execute(select(func.count()).select_from(stmt.subquery())).scalar()
        rows = [_patient_row(s, p, u) for p in s.execute(stmt.order_by(Patient.created_at.desc()).limit(limit)).scalars()]
        # Queue order: confirmed L1 first ... L5, then awaiting confirmation, then unassessed; oldest first within a group.
        rows.sort(key=lambda r: (r["status"] != "waiting", r["confirmed_level"] or (6 if r["awaiting_confirmation"] else 7), r["created_at"]))
        census = s.execute(select(func.count()).select_from(Patient).where(Patient.hospital_id == u.hospital_id, Patient.seed_census.is_(True),
                                                                       Patient.status == "admitted")).scalar()
        return {"total": total, "patients": rows, "seed_census_admitted": census}


@api.post("/patients")
def create_patient(b: PatientIn, u: User = Depends(allow("patient.register"))):
    if config.HOSTED_DEMO:
        # No names, contact details or externally meaningful identity numbers from hosted visitors.
        if b.full_name != "Demo Patient" or b.id_type != "unidentified" or any((b.id_number,b.national_id,b.phone,b.emergency_contact,b.emergency_phone,b.nationality)):
            fail(422,"Hosted demonstration accepts only generated fictional patient identities. Do not enter real personal information.")
        import secrets
        b=b.model_copy(update={"full_name":"Demo Patient " + secrets.token_hex(4).upper()})
    with transaction() as s:
        p = workflow.new_patient(s, u, b)
        return {"id": p.id}


@api.get("/patients/{pid}")
def patient_detail(pid: str, u: User = Depends(current_user)):
    with transaction() as s:
        p = s.get(Patient, pid) or fail(404, "Patient not found")
        if u.role in config.HOSPITAL_ROLES and p.hospital_id != u.hospital_id:
            if u.role not in ("coordinator", "manager", "clinician"):
                fail(403, "This patient is no longer in your hospital; use the authorized transfer workspace")
            out = s.execute(select(Transfer).where(Transfer.patient_id == pid, Transfer.origin == u.hospital_id)
                            .order_by(Transfer.created_at.desc())).scalars().first()
            if out is None:
                fail(403, "This record belongs to another hospital")
            # Transferred out: the sending hospital keeps a read-only record of the transfer (not the new hospital's chart)
            return {"transferred_out": True, "id": p.id, "full_name": p.id, "mrn": None,
                    "age": None, "sex": "—", "transfer": _transfer_dict(s, out, u),
                    "destination_name": s.get(Hospital, out.destination).name, "status_at_destination": out.state}
        p = _patient(s, pid, u)
        row = _patient_row(s, p, u)
        clinical = u.role in ("nurse", "clinician")
        hist = []
        for a in s.execute(select(Assessment).where(Assessment.patient_id == pid).order_by(Assessment.seq)).scalars():
            item = {"id": a.id, "seq": a.seq, "created_at": aware(a.created_at).isoformat(), "created_by": a.created_by,
                    "suggested_level": a.result.get("suggested_level"), "action": a.result["screen"]["action"],
                    "safety_level": workflow.safety_level(a.result), "reasons": list(a.result["screen"].get("reasons") or []),
                    "ml_status": a.result.get("status"), "model_source": a.result.get("primary_source"),
                    "stability": a.result["screen"]["assessment"]["stability"],
                    "confirmed_level": a.review["confirmed_level"] if a.review else None,
                    "reviewed_by": a.reviewed_by, "reviewed_at": aware(a.reviewed_at).isoformat() if a.reviewed_at else None}
            if clinical:
                item.update(result=a.result, review=a.review)
            if clinical:
                hist.append(item)
            else:
                hist.append({k: item[k] for k in ("id", "seq", "created_at", "confirmed_level", "reviewed_at")} | {"action": "restricted", "stability": "restricted", "suggested_level": None, "created_by": None, "reviewed_by": None})
        allocs = [{"hospital_id": x.hospital_id, "bed": s.get(Bed, x.bed_id).label, "ventilator": s.get(Ventilator, x.ventilator_id).code if x.ventilator_id else None,
                   "started_at": aware(x.started_at).isoformat(), "ended_at": aware(x.ended_at).isoformat() if x.ended_at else None,
                   "start_reason": x.start_reason, "end_reason": x.end_reason}
                  for x in s.execute(select(Allocation).where(Allocation.patient_id == pid, Allocation.hospital_id == u.hospital_id).order_by(Allocation.id)).scalars()]
        from . import transfers as service
        trs = [_transfer_dict(s, t, u) for t in s.execute(select(Transfer).where(Transfer.patient_id == pid, or_(Transfer.origin == u.hospital_id, Transfer.destination == u.hospital_id)).order_by(Transfer.created_at)).scalars() if service.transfer_visible(s, t, u)]
        lv = s.execute(select(VitalSign).where(VitalSign.patient_id == pid).order_by(VitalSign.taken_at.desc()).limit(1)).scalar_one_or_none() if clinical else None
        latest = ({k: getattr(lv, k) for k in ("hr", "sbp", "dbp", "rr", "spo2", "temp", "pain", "consciousness")} | {"taken_at": aware(lv.taken_at).isoformat()}) if lv else None
        profile = {k: getattr(p, k) for k in ("nationality", "phone", "emergency_contact", "emergency_phone", "gravida", "para", "abortions", "breastfeeding")} if clinical else {}
        return {**row, **profile, "assessments": hist, "allocations": allocs, "transfers": trs, "latest_vitals": latest}


class EDAction(Strict):
    action: Literal["assign", "release", "discharge", "left_before"]


@api.post("/patients/{pid}/ed-action")
def ed_action(pid: str, b: EDAction, u: User = Depends(current_user)):
    require(u, "nurse", "clinician")
    with transaction() as s:
        p = _patient(s,pid,u)
        lock_hospitals(s,p.hospital_id); s.refresh(p)
        clinical_scope(u,p.hospital_id)
        if p.status != "waiting" or workflow.active_transfer(s,p.id):
            fail(409,"Waiting patient without active transfer required")
        if b.action == "assign": e=ed_encounters.assign(s,p,u.username)
        elif b.action == "release": e=ed_encounters.release(s,p,u.username)
        else:
            if b.action == "discharge":
                require(u,"clinician")
                a=workflow.latest_assessment(s,p.id)
                if not a or not a.review: fail(409,"Physician-confirmed assessment required for ED discharge")
            e=ed_encounters.close(s,p,u.username,b.action)
            if not e: fail(409,"No active ED encounter")
            from .clinical import on_left
            on_left(s,p,u.username,b.action)
            p.status,p.discharged_at,p.cleared_assessment_id="discharged",utcnow(),None
        return {"ed_encounter":ed_encounters.describe(s,e),"patient_status":p.status}


@api.post("/patients/{pid}/assess")
def assess(pid: str, body: dict, u: User = Depends(allow("patient.assess"))):
    with transaction() as s:
        p = _patient(s, pid, u)
        return workflow.assess(s, u, p, body)


class ReviewIn(Strict):
    assessment_id: str
    level: int = Field(ge=1, le=5, strict=True)
    rationale: str = Field(min_length=1, max_length=1000)
    flags_acknowledged: bool
    escalation_addressed: bool = False


@api.post("/patients/{pid}/confirm")
def confirm(pid: str, b: ReviewIn, u: User = Depends(allow("triage.confirm"))):
    with transaction() as s:
        return workflow.confirm(s, u, _patient(s, pid, u), b.assessment_id, b.level, b.rationale, b.flags_acknowledged, b.escalation_addressed)


class NeedsIn(Strict):
    department: Literal["general", "icu"]
    specialty: Specialty
    vent: bool = False
    isolation: bool = False
    advanced: bool = False


class AdmitIn(NeedsIn):
    bed_id: int | None = None


class ClearIn(NeedsIn):
    assessment_id: str
    clinician_cleared: Literal[True]
    obstetric_review: bool = False  # required when the patient is 20+ weeks pregnant


@api.post("/patients/{pid}/admit")
def admit(pid: str, b: AdmitIn, u: User = Depends(allow("patient.admit"))):
    with transaction() as s:
        return workflow.admit(s, u, _patient(s, pid, u), b, b.bed_id)


@api.post("/patients/{pid}/discharge")
def discharge(pid: str, u: User = Depends(allow("patient.discharge"))):
    with transaction() as s:
        workflow.discharge(s, u, _patient(s, pid, u))
        return {"ok": True}


@api.post("/patients/{pid}/clear")
def clear(pid: str, b: ClearIn, u: User = Depends(allow("transfer.review.decide"))):
    """Legacy endpoint (v0.7 clients): records a 'suitable' physician decision on the patient's open transfer review."""
    from types import SimpleNamespace
    from . import transfers
    with transaction() as s:
        d = SimpleNamespace(**b.model_dump(), suitable=True, rationale="Clinically suitable for inter-hospital transfer",
                            receiving_care=f"{b.department.upper()} bed, {b.specialty.replace('_', ' ')}", escort=None, risks=None,
                            transport_level="als" if b.advanced or b.vent else "bls")
        transfers.decide(s, u, _patient(s, pid, u), d)
        return {"cleared": True}


@api.get("/patients/{pid}/candidates")
def candidates(pid: str, u: User = Depends(allow("transfer.rank"))):
    with transaction() as s:
        return [_public_candidate(c) for c in workflow.candidates(s, _patient(s, pid, u))]


def _public_candidate(c: dict | None) -> dict | None:
    """Another hospital's occupancy, staffing and forecast are not disclosed; only whether it can accept."""
    if not c:
        return c
    out = {k: c[k] for k in ("id", "name", "short_name", "eligible", "reasons", "minutes", "rank", "score", "penalty", "forecast_status", "threshold") if k in c}
    out["pressure"] = pressure_band(c.get("peak"))
    out["explanation"] = candidate_explanation(out)
    return out


def candidate_explanation(c: dict) -> str:
    """Plain-language reason for the position: mandatory requirements first, then the ranking criteria."""
    if not c.get("eligible"):
        return "Excluded (a mandatory requirement is not met): " + "; ".join(c.get("reasons") or ["not eligible"]) + "."
    txt = "Meets every mandatory requirement (staffed bed, specialty, equipment, transport). "
    if c.get("minutes") is not None:
        txt += f"About {c['minutes']:.0f} min by road. "
    band = c.get("pressure")
    if band == "unknown":
        txt += "Forecast unavailable, so it is ranked after hospitals with a forecast (a missing forecast is never read as low pressure)."
    else:
        txt += f"Predicted 7-day bed pressure: {band.replace('_', ' ')}" + (" (adds a ranking penalty)." if (c.get("penalty") or 0) > 0 else " (no penalty).")
    return txt


def pressure_band(peak) -> str:
    """Model 2's predicted 7-day peak, shared with other hospitals only as a band (not the exact figure)."""
    if peak is None:
        return "unknown"
    return "low" if peak < 80 else "moderate" if peak < 90 else "high" if peak < 100 else "very_high"


class RequestIn(Strict):
    destination: str


@api.post("/patients/{pid}/transfer")
def request_transfer(pid: str, b: RequestIn, u: User = Depends(allow("transfer.request"))):
    from . import transfers
    with transaction() as s:
        return {"id": transfers.request(s, u, _patient(s, pid, u), b.destination).id}


# ------------------------------------------------------------------ transfers
def _transfer_dict(s, t: Transfer, u: User):
    from . import transfers as service
    if not service.transfer_visible(s, t, u):
        fail(403, "Transfer is outside your assigned care or transport scope")
    names = {h.id: h.short_name for h in s.execute(select(Hospital)).scalars()}
    bed = s.get(Bed, t.bed_id) if t.bed_id else None
    recheck_valid = setting(s, "recheck_valid_minutes")
    row = {"id": t.id, "patient_id": t.patient_id if u.hospital_id in (t.origin, t.destination) else None, "origin": t.origin, "destination": t.destination,
            "origin_name": names.get(t.origin), "destination_name": names.get(t.destination), "state": t.state,
            "confirmed_level": t.confirmed_level if u.hospital_id in (t.origin, t.destination) else None, "department_kind": t.department_kind, "specialty": t.specialty,
            "needs_vent": t.needs_vent, "needs_isolation": t.needs_isolation, "needs_advanced": t.needs_advanced,
            "ranking": _public_candidate(t.ranking), "bed": bed.label if bed else None, "ambulance_id": t.ambulance_id,
            "reserved_until": aware(t.reserved_until).isoformat() if t.reserved_until else None,
            "recheck_at": aware(t.recheck_at).isoformat() if t.recheck_at else None,
            "recheck_current": bool(t.recheck_at and (utcnow() - aware(t.recheck_at)).total_seconds() <= recheck_valid * 60),
            "recheck_by": t.recheck_by if u.hospital_id in (t.origin, t.destination) else None, "reason": t.reason if u.hospital_id in (t.origin, t.destination) else None, "ambulance_returned": t.ambulance_returned, "requested_by": t.requested_by,
            "created_at": aware(t.created_at).isoformat(), "updated_at": aware(t.updated_at).isoformat(),
            "departed_at": aware(t.departed_at).isoformat() if t.departed_at else None,
            "arrived_at": aware(t.arrived_at).isoformat() if t.arrived_at else None,
            "handover": _handover(s, t) if u.hospital_id in (t.origin, t.destination) and can(u, "transfer.handover.view") and t.state in workflow.ACTIVE else None,
            **_transfer_v08(s, t, u, names)}
    from .access_policy import transfer_summary
    return transfer_summary(row, u)


def _transfer_v08(s, t: Transfer, u: User, names: dict) -> dict:
    """v0.8 fields: initiation, two-step receiving review, transport, tasks, blockers, who acts next, permitted actions, events."""
    from . import transfers
    from .tables import TransferTask, TransferEvent, AmbulanceTrip, TransferReview
    involved = u.hospital_id in (t.origin, t.destination)
    trip = s.execute(select(AmbulanceTrip).where(AmbulanceTrip.transfer_id == t.id)).scalar_one_or_none()
    amb = s.get(Ambulance, trip.ambulance_id) if trip else None
    iso = lambda x: aware(x).isoformat() if x else None
    rv = s.get(TransferReview, t.review_id) if t.review_id else None
    p = s.get(Patient, t.patient_id)
    out = {"initiation": t.initiation, "review_status": t.review_status, "info_request": t.info_request if involved else None, "info_response": t.info_response if involved else None,
           "clinical_accepted_by": t.clinical_accepted_by, "operational_confirmed_by": t.operational_confirmed_by,
           "identity_confirmed_by": t.identity_confirmed_by, "handover_notes": t.handover_notes if involved else None,
           "outcome": t.outcome if involved else None, "waiting_on": transfers.waiting_on(s, t, names),
           "patient_name": p.full_name if involved and u.role in config.STAFF_ROLES else None,
           "transport": {"level": trip.level, "ambulance": amb.call_sign if amb else None, "ambulance_id": trip.ambulance_id,
                         "crew": trip.crew if involved else None, "reporting_staff_id": (employee.staff_id if (employee := transfers.assigned_account(s, t, trip)) and can(u, "transfer.dispatch") and u.hospital_id == t.origin else None), "status": trip.status, "planned_minutes": trip.planned_minutes, "delay_minutes": trip.delay_minutes,
                         "updates": (trip.updates or []) if involved else [], "assigned_by": trip.assigned_by if involved else None, "departed_at": iso(trip.departed_at),
                         "arrived_at": iso(trip.arrived_at), "returned_at": iso(trip.returned_at)} if trip and (involved or u.role in ("regional", "admin")) else None,
           "decision": {"rationale": rv.rationale, "receiving_care": rv.receiving_care, "transport_level": rv.transport_level, "escort": rv.escort,
                        "risks": rv.risks, "decided_by": rv.decided_by, "nurse_summary": rv.nurse_summary, "nurse_by": rv.nurse_by}
           if rv and involved and can(u, "transfer.handover.view") else
           ({"transport_level": rv.transport_level, "escort": rv.escort, "risks": rv.risks} if rv and involved else None),
           "tasks": [{"id": k.id, "hospital_id": k.hospital_id, "role": k.role, "title": k.title, "mandatory": k.mandatory, "status": k.status,
                      "done_by": k.done_by, "done_at": iso(k.done_at), "note": k.note, "mine": k.role == u.role and k.hospital_id == u.hospital_id}
                     for k in s.execute(select(TransferTask).where(TransferTask.transfer_id == t.id).order_by(TransferTask.id)).scalars()] if involved else [],
           "blockers": transfers.departure_blockers(s, t) if t.state == "accepted" and involved else [],
           "next_actions": [{"action": a, "label": transfers.LABELS[a]} for a in transfers.allowed(s, t, u)],
           "events": [{"kind": e.kind, "actor": e.actor if involved else None, "hospital_id": e.hospital_id, "at": iso(e.created_at),
                       "detail": e.detail if involved else {}}
                      for e in s.execute(select(TransferEvent).where(TransferEvent.transfer_id == t.id).order_by(TransferEvent.id)).scalars()]}
    return out


def _handover(s, t: Transfer) -> dict:
    """Clinical handover packet: what the receiving hospital needs to accept and care for the patient (shared once requested)."""
    from .tables import MedOrder
    p = s.get(Patient, t.patient_id)
    a = s.get(Assessment, t.assessment_id) if t.assessment_id else None
    v = s.execute(select(VitalSign).where(VitalSign.patient_id == p.id).order_by(VitalSign.taken_at.desc()).limit(1)).scalar_one_or_none()
    meds = [f"{m.drug} {m.dose} {m.route}" + (f" q{m.frequency_hours}h" if m.frequency_hours else " PRN")
            for m in s.execute(select(MedOrder).where(MedOrder.patient_id == p.id, MedOrder.status == "active")).scalars()]
    return {"name": p.full_name, "mrn": p.mrn, "age": p.age, "sex": p.sex, "diagnosis": p.diagnosis, "conditions": p.conditions,
            "allergies": p.allergies or "Not recorded", "blood_type": p.blood_type, "pregnancy_status": p.pregnancy_status,
            "gestation_weeks": p.gestation_weeks, "ai_level": a.result.get("suggested_level") if a else None,
            "confirmed_level": t.confirmed_level, "confirmed_by": a.reviewed_by if a else None,
            "rationale": (a.review or {}).get("rationale") if a else None,
            "vitals": ({k: getattr(v, k) for k in ("hr", "sbp", "dbp", "rr", "spo2", "temp", "news2", "consciousness", "on_oxygen")}
                       | {"taken_at": aware(v.taken_at).isoformat()}) if v else None,
            "medications": meds}


@api.get("/transfers")
def transfers(u: User = Depends(allow("transfer.view")), direction: Literal["all", "incoming", "outgoing"] = "all", active_only: bool = False):
    with transaction() as s:
        q = select(Transfer)
        if u.hospital_id:
            q = q.where(Transfer.destination == u.hospital_id) if direction == "incoming" else \
                q.where(Transfer.origin == u.hospital_id) if direction == "outgoing" else \
                q.where(or_(Transfer.origin == u.hospital_id, Transfer.destination == u.hospital_id))
        if active_only:
            q = q.where(Transfer.state.in_(workflow.ACTIVE) | ((Transfer.state == "arrived") & Transfer.ambulance_returned.is_(False)))
        from . import transfers as service
        return [_transfer_dict(s, t, u) for t in s.execute(q.order_by(Transfer.created_at.desc()).limit(300)).scalars() if service.transfer_visible(s, t, u)]


class ActionIn(Strict):
    action: Literal["clinical_accept", "request_info", "provide_info", "decline", "accept", "assign_transport", "assign_crew", "clinical_recheck",
                    "clinical_hold", "cancel", "depart", "transit_update", "swap_ambulance", "divert", "return_to_origin", "arrive", "return"]
    reason: str = Field(default="", max_length=1000)
    recheck: bool = False
    ambulance_id: str | None = Field(default=None, max_length=40)
    crew: str = Field(default="", max_length=200)
    crew_staff_id: int | None = Field(default=None, gt=0)
    destination: str | None = Field(default=None, max_length=16)
    kind: Literal["delay", "incident", "deterioration", "note"] = "note"
    text: str = Field(default="", max_length=300)
    delay_minutes: int = Field(default=0, ge=0, le=600)
    identity_confirmed: bool = False
    handover_notes: str = Field(default="", max_length=2000)
    idempotency_key: str | None = Field(default=None, max_length=80)


@api.post("/transfers/{tid}/action")
def transfer_action(tid: str, b: ActionIn, request: Request, u: User = Depends(current_user)):
    from . import transfers
    key = b.idempotency_key or request.headers.get("Idempotency-Key")
    with transaction() as s:
        t = transfers.act(s, u, tid, b.action, b, key[:80] if key else None)
        return _transfer_dict(s, t, u)


# ------------------------------------------------------------------ forecasts & alerts
@api.get("/research/ed-forecast")
def research_ed_forecast(episode_id: str = Query(default="E001", max_length=20),
                         hospital_id: str = Query(default="JED01", max_length=20), u: User = Depends(current_user)):
    """Archived, synthetic ED episode; deliberately not a live hospital forecast or a transfer input."""
    from .selected_adapter import ed_demo
    try:
        return ed_demo(episode_id, hospital_id)
    except ValueError as e:
        fail(422, str(e))


@api.get("/forecasts/{hid}")
def forecast(hid: str, u: User = Depends(current_user)):
    if u.hospital_id and u.hospital_id != hid:
        fail(403, "Not permitted")
    with transaction() as s:
        _hospital_or_404(s, hid)
        out = {}
        for k in ("general", "icu"):
            d = department(s, hid, k)
            f = forecasting.usable(s, hid, k)
            hist = s.execute(select(Snapshot).where(Snapshot.hospital_id == hid, Snapshot.kind == k).order_by(Snapshot.day.desc()).limit(21)).scalars().all()[::-1]
            out[k] = {"forecast": f, "current": dept_state(s, d), "dirty": d.forecast_dirty,
                      "history": [{"day": r.day.isoformat(), "staffed": r.staffed, "occupied": r.occupied, "source": r.source,
                                   "rate": round(100 * r.occupied / r.staffed, 2) if r.staffed else None} for r in hist],
                      "comparison": forecasting.comparison(s, hid, k)}
        return out


@api.get("/forecasts/{hid}/ed")
def hospital_ed_forecast(hid: str, u: User = Depends(current_user)):
    """Hospital-scoped simulation; never used to reserve beds or authorize transfers."""
    if u.hospital_id and u.hospital_id != hid:
        fail(403, "Not permitted")
    if not u.hospital_id and u.role not in ("admin", "regional"):
        fail(403, "Not permitted")
    from .ed_flow import view
    with transaction() as s:
        _hospital_or_404(s, hid)
        return view(s, hid)


@api.post("/forecasts/{hid}/refresh")
def forecast_refresh(hid: str, u: User = Depends(current_user)):
    resource_scope(u, hid)
    with transaction() as s:
        _hospital_or_404(s, hid)
        n = forecasting.refresh_due(s, trigger="manual", force=True, hospital_id=hid)
        audit(s, u, "forecast_refreshed", hid, n, hospital_id=hid)
        return {"computed": n}


@api.get("/alerts")
def alerts(u: User = Depends(current_user), include_closed: bool = False):
    with transaction() as s:
        q = select(Alert)
        if u.hospital_id:
            q = q.where(Alert.hospital_id == u.hospital_id)
        if not include_closed:
            q = q.where(Alert.closed_at.is_(None))
        names = {h.id: h.short_name for h in s.execute(select(Hospital)).scalars()}
        return [{**_alert_dict(a), "hospital_name": names.get(a.hospital_id)} for a in s.execute(q.order_by(case((Alert.closed_at.is_not(None), 1), else_=0), case({"critical_actual":0,"high_actual":1,"warning":2,"stale":3,"watch":4}, value=Alert.level, else_=5), Alert.escalated_at.desc()).limit(200)).scalars()]


@api.post("/alerts/{aid}/ack")
def alert_ack(aid: int, u: User = Depends(allow("alerts.ack"))):
    with transaction() as s:
        a = s.get(Alert, aid) or fail(404, "Alert not found")
        if u.hospital_id and a.hospital_id != u.hospital_id:
            fail(403, "Not your hospital's alert")
        lock_hospitals(s, a.hospital_id); s.refresh(a)
        if a.closed_at or a.acknowledged_at:
            fail(409, "Alert is closed or already acknowledged")
        a.acknowledged_by, a.acknowledged_at = u.username, utcnow()
        audit(s, u, "alert_acknowledged", aid, a.level, hospital_id=a.hospital_id)
        return {"ok": True}


# ------------------------------------------------------------------ audit
@api.get("/audit")
def audit_log(u: User = Depends(allow("audit.read")), limit: int = Query(300, le=1000)):
    with transaction() as s:
        q = select(Audit).order_by(Audit.id.desc()).limit(limit)
        if u.role == "manager":
            q = q.where(Audit.hospital_id == u.hospital_id)
        elif u.role == "regional":
            q = q.where(Audit.event.like("transfer_%"))
        return [audit_summary(a) for a in s.execute(q).scalars()]


# ------------------------------------------------------------------ administration
class HospitalIn(Strict):
    id: str = Field(pattern=r"^[A-Z0-9]{3,12}$")
    name: str = Field(min_length=3, max_length=200)
    short_name: str = Field(min_length=2, max_length=60)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    location_quality: str = Field(default="entered by administrator", max_length=200)
    published_beds: int | None = Field(default=None, ge=0)
    source_url: str = Field(default="", max_length=500)
    general_beds: int = Field(ge=0, le=3000)
    icu_beds: int = Field(ge=0, le=500)
    isolation_beds: int = Field(default=0, ge=0)
    general_nurses_on_shift: int = Field(ge=0)
    icu_nurses_on_shift: int = Field(ge=0)
    general_beds_per_nurse: int = Field(default=5, ge=1, le=20)
    icu_beds_per_nurse: int = Field(default=2, ge=1, le=10)
    ventilators: int = Field(default=0, ge=0, le=500)
    specialties: list[Specialty] = []


@api.get("/admin/hospitals")
def admin_hospitals(u: User = Depends(allow("admin.hospitals"))):
    with transaction() as s:
        return [hospital_summary(s, h) for h in s.execute(select(Hospital).order_by(Hospital.id)).scalars()]


@api.post("/admin/hospitals")
def admin_hospital_create(b: HospitalIn, u: User = Depends(allow("admin.hospitals"))):
    """Create a hospital with its general and ICU departments, rooms, beds, nurse roster, ventilators and routes.
    It starts with zero patients and no history; Model 2 becomes available after 14 days of observations."""
    if b.isolation_beds > b.icu_beds:
        fail(422, "Isolation beds cannot exceed ICU beds")
    with transaction() as s:
        if s.get(Hospital, b.id) or s.execute(select(Hospital).where(Hospital.name == b.name)).first():
            fail(409, "Hospital id or name already exists")
        now = utcnow()
        s.add(Hospital(id=b.id, name=b.name, short_name=b.short_name, latitude=b.latitude, longitude=b.longitude,
                       location_quality=b.location_quality, identity_type="administrator_entered", data_origin="Entered by administrator",
                       published_beds=b.published_beds, source_url=b.source_url, active=True, created_at=now))
        s.flush()
        for k, beds, nurses, bpn in (("general", b.general_beds, b.general_nurses_on_shift, b.general_beds_per_nurse),
                                     ("icu", b.icu_beds, b.icu_nurses_on_shift, b.icu_beds_per_nurse)):
            d = Department(hospital_id=b.id, kind=k, name="Adult general ward" if k == "general" else "Adult ICU", beds_per_nurse=bpn,
                           verified_at=now, forecast_dirty=True)
            s.add(d); s.flush()
            per = 4 if k == "general" else 1
            for i in range(beds):
                if i % per == 0:
                    room = Room(department_id=d.id, label=f"{'G' if k == 'general' else 'ICU'}-{i // per + 1:03}", isolation=k == "icu" and i < b.isolation_beds)
                    s.add(room); s.flush()
                s.add(Bed(room_id=room.id, label=f"{room.label}-{i % per + 1}" if per > 1 else room.label, status="available"))
            for n in range(nurses):
                s.add(Staff(hospital_id=b.id, department_id=d.id, code=f"{b.id}-{k[0].upper()}-RN{n + 1:03}",
                            display_name=f"Nurse {k[0].upper()}-{n + 1:03}", role="nurse", on_shift=True))
        for i in range(b.ventilators):
            s.add(Ventilator(hospital_id=b.id, code=f"{b.id}-VENT-{i + 1:02}", status="operational"))
        for sp in sorted(set(b.specialties)):
            s.add(Capability(hospital_id=b.id, specialty=sp))
        for other in s.execute(select(Hospital).where(Hospital.id != b.id)).scalars():
            m = estimated_minutes((b.latitude, b.longitude), (other.latitude, other.longitude))
            s.add(Route(origin=b.id, destination=other.id, minutes=m, source="estimated_from_coordinates"))
            s.add(Route(origin=other.id, destination=b.id, minutes=m, source="estimated_from_coordinates"))
        s.flush()
        touch(s, b.id)
        audit(s, u, "hospital_created", b.id, b.name, hospital_id=b.id)
        return {"id": b.id}


class HospitalPatch(Strict):
    name: str | None = Field(default=None, min_length=3, max_length=200)
    short_name: str | None = Field(default=None, min_length=2, max_length=60)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    active: bool | None = None
    source_url: str | None = Field(default=None, max_length=500)


@api.patch("/admin/hospitals/{hid}")
def admin_hospital_patch(hid: str, b: HospitalPatch, u: User = Depends(allow("admin.hospitals"))):
    with transaction() as s:
        h = _hospital_or_404(s, hid)
        if b.active is False and s.execute(select(Transfer).where(or_(Transfer.origin == hid, Transfer.destination == hid), Transfer.state.in_(workflow.ACTIVE))).first():
            fail(409, "Resolve active transfers before deactivating this hospital")
        for k, v in b.model_dump(exclude_none=True).items():
            setattr(h, k, v)
        audit(s, u, "hospital_updated", hid, b.model_dump(exclude_none=True), hospital_id=hid)
        return {"ok": True}


@api.get("/admin/routes")
def admin_routes(u: User = Depends(allow("admin.routes.read"))):
    with transaction() as s:
        return [{"origin": r.origin, "destination": r.destination, "minutes": r.minutes, "source": r.source}
                for r in s.execute(select(Route).order_by(Route.origin, Route.destination)).scalars()]


class RouteIn(Strict):
    minutes: float = Field(gt=0, le=600)


@api.put("/admin/routes/{origin}/{destination}")
def admin_route_put(origin: str, destination: str, b: RouteIn, u: User = Depends(allow("admin.routes.write"))):
    with transaction() as s:
        r = s.get(Route, (origin, destination)) or fail(404, "Route not found")
        r.minutes, r.source = b.minutes, "administrator"
        audit(s, u, "route_updated", f"{origin}->{destination}", b.minutes, hospital_id=None)
        return {"ok": True}


class UserIn(Strict):
    username: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]{2,59}$")
    display_name: str = Field(min_length=2, max_length=100)
    role: Literal["nurse", "clinician", "manager", "coordinator", "bed_manager", "resource_officer", "dispatcher", "transport",
                  "regional", "admin"]
    hospital_id: str | None = None
    temporary_password: str = Field(max_length=200)
    employee_no: str | None = Field(default=None,max_length=20)


@api.get("/admin/users")
def admin_users(u: User = Depends(allow("admin.users"))):
    with transaction() as s:
        return [{**user_dict(a), "active": a.active, "locked": bool(a.locked_until and aware(a.locked_until) > utcnow()),
                 "last_login_at": aware(a.last_login_at).isoformat() if a.last_login_at else None}
                for a in s.execute(select(Account).order_by(Account.hospital_id, Account.username)).scalars()]


@api.post("/admin/users")
def admin_user_create(b: UserIn, u: User = Depends(allow("admin.users"))):
    if (b.role in config.STAFF_ROLES) != bool(b.hospital_id):
        fail(422, "Hospital staff roles need a hospital; regional/admin roles must not have one")
    if p := password_problem(b.temporary_password):
        fail(422, p)
    with transaction() as s:
        if s.get(Account, b.username):
            fail(409, "Username already exists")
        st=None
        if b.hospital_id:
            _hospital_or_404(s, b.hospital_id); lock_hospitals(s,b.hospital_id)
            if not b.employee_no: fail(422,"An existing employee number is required for hospital staff")
            st=s.scalars(select(Staff).where(func.lower(Staff.employee_no)==b.employee_no.lower())).first()
            if not staff_matches(st,b.role,b.hospital_id): fail(422,"Employee is inactive or does not match hospital and role")
            if s.scalars(select(Account).where(Account.staff_id==st.id)).first(): fail(409,"Employee already has an account")
        elif b.employee_no: fail(422,"Regional and admin accounts cannot link hospital staff")
        s.add(Account(username=b.username, display_name=st.display_name if st else b.display_name, role=b.role, hospital_id=b.hospital_id,
                      staff_id=st.id if st else None,email=st.email if st else None,
                      password_hash=hash_password(b.temporary_password), must_change_password=True, created_at=utcnow()))
        audit(s, u, "user_created", b.username, b.role, hospital_id=b.hospital_id)
        return {"ok": True}


class UserPatch(Strict):
    active: bool | None = None
    temporary_password: str | None = Field(default=None, max_length=200)
    unlock: bool = False


@api.patch("/admin/users/{username}")
def admin_user_patch(username: str, b: UserPatch, u: User = Depends(allow("admin.users"))):
    with transaction() as s:
        a = s.get(Account, username) or fail(404, "User not found")
        if username == u.username and b.active is False:
            fail(409, "You cannot deactivate your own account")
        if b.active is not None:
            a.active = b.active
            if not b.active:
                for row in s.execute(select(AuthSession).where(AuthSession.username == username)).scalars():
                    s.delete(row)
        if b.temporary_password:
            if p := password_problem(b.temporary_password):
                fail(422, p)
            a.password_hash, a.must_change_password = hash_password(b.temporary_password), True
        if b.unlock:
            a.locked_until, a.failed_attempts = None, 0
        audit(s, u, "user_updated", username, {k: v for k, v in b.model_dump(exclude_none=True).items() if k != "temporary_password"}, hospital_id=a.hospital_id)
        return {"ok": True}


@api.get("/admin/settings")
def admin_settings(u: User = Depends(allow("admin.settings"))):
    with transaction() as s:
        return {k: setting(s, k) for k in config.DEFAULT_SETTINGS}


class SettingsIn(Strict):
    stale_hours: float | None = Field(default=None, gt=0, le=168)
    reservation_ttl_minutes: float | None = Field(default=None, ge=5, le=1440)
    recheck_valid_minutes: float | None = Field(default=None, ge=5, le=480)
    forecast_refresh_hours: float | None = Field(default=None, ge=0.25, le=48)
    forecast_max_age_hours: float | None = Field(default=None, ge=1, le=168)
    ranking_peak_threshold: float | None = Field(default=None, ge=50, le=100)
    education_slots_per_day: float | None = Field(default=None, ge=0, le=20)
    roster_request_deadline_day: float | None = Field(default=None, ge=1, le=28)


@api.put("/admin/settings")
def admin_settings_put(b: SettingsIn, u: User = Depends(allow("admin.settings"))):
    with transaction() as s:
        for k, v in b.model_dump(exclude_none=True).items():
            row = s.get(Setting, k)
            if row:
                row.value = v
            else:
                s.add(Setting(key=k, value=v))
        audit(s, u, "settings_updated", "settings", b.model_dump(exclude_none=True), hospital_id=None)
    return admin_settings(u)


@api.post("/admin/verify-all")
def admin_verify_all(u: User = Depends(allow("admin.system"))):
    with transaction() as s:
        for h in s.execute(select(Hospital).where(Hospital.active.is_(True))).scalars():
            touch(s, h.id)
        audit(s, u, "capacity_verified_all", "ALL", "Synthetic counts re-verified unchanged (demo control)", hospital_id=None)
        return {"ok": True}


@api.get("/admin/system")
def admin_system(u: User = Depends(allow("admin.system"))):
    with transaction() as s:
        counts = {name: s.execute(select(func.count()).select_from(t)).scalar() for name, t in
                  (("hospitals", Hospital), ("beds", Bed), ("patients", Patient), ("staff", Staff), ("ventilators", Ventilator),
                   ("ambulances", Ambulance), ("transfers", Transfer), ("forecast_runs", ForecastRun),
                   ("alerts_total", Alert), ("accounts", Account), ("audit_events", Audit))}
        meta = {m.key: m.value for m in s.execute(select(Meta)).scalars()}
    return {"version": config.VERSION, "database": "sqlite" if config.DATABASE_URL.startswith("sqlite") else "postgresql",
            "timezone": str(config.TIMEZONE), "today": today().isoformat(), "scheduler": scheduler.STATUS, "counts": counts,
            "meta": meta, "artifacts": verify_artifacts()}


@api.post("/admin/scheduler/run")
def admin_scheduler_run(u: User = Depends(allow("admin.system"))):
    return scheduler.tick()
