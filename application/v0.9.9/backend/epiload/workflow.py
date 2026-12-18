"""Clinical and transfer workflow services. Rules carried over unchanged from the verified v0.1.1 prototype:
* Model 1 output is advisory; a clinician confirms/corrects; a new assessment invalidates clearance;
* transfer clearance needs a confirmed, stable, non-L1, non-escalated latest assessment;
* request reserves nothing; acceptance atomically reserves bed (+ isolation bed) + ventilator + origin ambulance;
* predeparture clinician recheck; departure releases origin resources only for admitted patients;
* arrival converts reservation to occupation; ambulance returns explicitly; duplicates are rejected.
New in v0.2: reservations expire (reserved_until), individual ventilators, allocation history, per-hospital locks."""
import re, secrets
from datetime import timedelta
from sqlalchemy import select, update, func
from sqlalchemy.orm import Session
from pydantic import ValidationError
from .db import utcnow, aware, lock_hospitals
from .security import fail, User
from .tables import Patient, Assessment, Transfer, Bed, Ventilator, Ambulance, Allocation, Hospital, Room
from .inventory import (department, dept_state, fit_reasons, free_bed, free_ventilator, compatible_ambulances, touch,
                        audit, setting, route_minutes)
from . import frozen_models as fm, forecasting

ACTIVE = ("requested", "accepted", "in_transit")


def model_id(x: str) -> str:
    """The frozen Model 1 API only accepts identifiers matching ^DEMO-[A-Za-z0-9_-]{1,40}$ (a research safeguard
    that inputs are synthetic). Platform IDs are passed through this deterministic alias; the frozen code is unchanged."""
    return "DEMO-" + re.sub(r"[^A-Za-z0-9_-]", "_", x)[:40]


def latest_assessment(s: Session, pid: str) -> Assessment | None:
    return s.execute(select(Assessment).where(Assessment.patient_id == pid).order_by(Assessment.seq.desc()).limit(1)).scalar_one_or_none()


def active_transfer(s: Session, pid: str) -> Transfer | None:
    return s.execute(select(Transfer).where(Transfer.patient_id == pid, Transfer.state.in_(ACTIVE))).scalar_one_or_none()


def is_cleared(s: Session, p: Patient) -> bool:
    a = latest_assessment(s, p.id)
    return bool(a and a.review and p.cleared_assessment_id == a.id and clearance_gate(a) is None)


LIFE_THREAT = ("airway_compromise", "severe_respiratory_distress", "circulatory_instability", "active_seizure", "severe_bleeding",
               "immediate_intervention_needed", "unresponsive")


def safety_level(result: dict) -> int | None:
    """Provisional level from Model 1's own safety pre-check, used until a physician confirms.
    When the pre-check finds life-threatening signs, Model 1 escalates *before* its ML prediction (by design), so it
    gives no ML level. The platform shows that escalation as Level 1 (life-threatening sign present) or Level 2
    (escalated for other reasons, e.g. unknown critical findings). It is a rule, not an ML prediction."""
    sc = result.get("screen") or {}
    if sc.get("action") != "immediate_escalation":
        return None
    return 1 if set(sc.get("reasons") or ()) & set(LIFE_THREAT) else 2


def clearance_gate(a: Assessment) -> str | None:
    """Why the latest confirmed assessment does not allow transfer clearance (None = allowed)."""
    sc = a.result["screen"]
    if a.review and a.review["confirmed_level"] == 1:
        return "Transfer clearance is blocked: the confirmed triage level is 1 (resuscitation). Stabilise first, then reassess."
    if sc["assessment"]["stability"] != "stable":
        return "Transfer clearance is blocked: the assessment records the patient as not stable. Reassess once the patient is stable."
    if sc["action"] == "immediate_escalation":
        found = [f.replace("_", " ") for f in (sc.get("reasons") or []) if f not in ("model_unavailable",)][:4]
        return ("Transfer clearance is blocked: the triage safety check flagged this assessment for immediate clinical escalation"
                + (f" ({', '.join(found)})" if found else "")
                + ". Answer every critical finding (Yes/No, not Unknown), resolve them, then reassess the patient.")
    return None


def clearance_problem(s: Session, p: Patient) -> str | None:
    a = latest_assessment(s, p.id)
    if not a or not a.review:
        return None
    return clearance_gate(a)


PREG_WEEKS_OBSTETRIC = 20


def next_mrn(s: Session, hospital_id: str) -> str:
    prefix = hospital_id[3:]
    last = s.execute(select(func.max(Patient.mrn)).where(Patient.mrn.like(prefix + "%"), func.length(Patient.mrn) == len(prefix) + 7)).scalar()
    return f"{prefix}{(int(last[len(prefix):]) + 1) if last else 100001:07d}"


def new_patient(s: Session, u: User, b) -> Patient:
    lock_hospitals(s,u.hospital_id)
    from .clinical import age_from_dob
    from .clinical import valid_national_id
    nid = (b.id_number or b.national_id or "").strip().upper() or None
    idt = b.id_type or ("unidentified" if not nid else "national_id" if nid[:1] == "1" else "iqama" if nid[:1] == "2" else "passport")
    if not nid and idt != "unidentified":
        fail(422, "Enter the ID number, or choose 'Unidentified' for an emergency patient without ID")
    if idt in ("national_id", "iqama"):
        first = "1" if idt == "national_id" else "2"
        if not (nid and len(nid) == 10 and nid.isdigit() and nid[0] == first):
            fail(422, f"{'Saudi National ID' if idt == 'national_id' else 'Iqama number'} must be 10 digits starting with {first}")
        if not valid_national_id(nid):
            fail(422, "This number fails the ID check digit (the last digit). Please re-check it against the card")
    elif idt == "passport" and nid and not (5 <= len(nid) <= 12 and nid.isalnum()):
        fail(422, "Passport number must be 5–12 letters or digits")
    elif idt == "gcc_id" and nid and not (8 <= len(nid) <= 15 and nid.isdigit()):
        fail(422, "GCC ID must be 8–15 digits")
    if idt == "unidentified":
        nid = None
    for ph in (b.phone, b.emergency_phone):
        if ph and not __import__("re").fullmatch(r"(05\d{8}|\+9665\d{8}|\+\d{8,15})", ph.replace(" ", "")):
            fail(422, "Phone numbers must look like 05XXXXXXXX or +9665XXXXXXXX")
    preg = b.pregnancy_status or ("not_applicable" if b.sex == "Male" else "unknown")
    if b.sex == "Male" and preg not in ("not_applicable",):
        fail(422, "Pregnancy status applies to female patients only")
    if preg == "pregnant" and not b.gestation_weeks:
        fail(422, "Enter the gestation in weeks for a pregnant patient")
    age = age_from_dob(b.date_of_birth)
    if age < 18 or age > 120:
        fail(422, "Adult patients only (18–120 years)")
    if nid and s.execute(select(Patient).where(Patient.id_number == nid, Patient.hospital_id == u.hospital_id,
                                       Patient.status.in_(("waiting", "admitted", "in_transit")))).first():
        fail(409, "A patient with this ID number already has an active encounter at this hospital")
    pid = "P-" + secrets.token_hex(5)
    p = Patient(id=pid, mrn=next_mrn(s, u.hospital_id), hospital_id=u.hospital_id, age=age, sex=b.sex, status="waiting",
                created_at=utcnow(), created_by=u.username, full_name=b.full_name.strip(),
                national_id=nid if idt in ("national_id", "iqama") else None, id_type=idt, id_number=nid,
                nationality=(b.nationality or ("Saudi" if idt == "national_id" else None)), phone=(b.phone or "").replace(" ", "") or None,
                emergency_contact=b.emergency_contact, emergency_phone=(b.emergency_phone or "").replace(" ", "") or None,
                blood_type=b.blood_type, pregnancy_status=preg, gestation_weeks=b.gestation_weeks if preg == "pregnant" else None,
                gravida=b.gravida, para=b.para, abortions=b.abortions, breastfeeding=b.breastfeeding and b.sex == "Female",
                date_of_birth=b.date_of_birth, allergies=(b.allergies or "").strip(), diagnosis="", conditions=[],
                source="registered")
    if getattr(b, "encounter", "emergency") == "clinic":
        p.status = "discharged"  # outpatient: no active hospital encounter until the clinic refers them
    s.add(p)
    s.flush()
    if p.status == "waiting":
        from .ed_encounters import open_encounter
        open_encounter(s,p,u.username)
    audit(s, u, "patient_registered", pid)
    return p


def assess(s: Session, u: User, p: Patient, body: dict) -> dict:
    if p.status not in ("waiting", "admitted"):
        fail(409, "Patient is not assessable here")
    for key in ("observations", "measurements"):
        if key in body and not isinstance(body[key], dict):
            fail(422, f"{key} must be an object")
    validate_measurements(body)
    prev, t = latest_assessment(s, p.id), active_transfer(s, p.id)
    if t and t.state in ("accepted", "in_transit"):
        fail(409, "Cancel the accepted transfer (or place a clinical hold) before reassessment")
    if prev and (body.get("observations") or {}).get("change") == "not_applicable":
        fail(422, "Reassessment requires a change observation")
    payload = {**body, "synthetic": True, "patient_id": model_id(p.id), "assessor_id": model_id(u.username), "age": p.age, "sex": p.sex}
    try:
        r = fm.run_triage(payload, prev.result if prev else None, prev.review if prev else None)
    except (ValueError, ValidationError) as e:
        fail(422, str(e))
    except Exception:  # model outage: nothing is recorded or changed; clinicians continue with clinical judgement
        import logging
        logging.getLogger("epiload").exception("Model 1 failure")
        fail(503, "Model 1 decision support is unavailable right now. Nothing was recorded; retry shortly or escalate clinically.")
    if t and t.state == "requested":
        t.state, t.reason, t.updated_at = "cancelled", "Superseded by reassessment", utcnow()
        audit(s, u, "transfer_cancelled", t.id, "reassessment")
        from .transfers import event
        event(s, t, "cancel", u.username, u.hospital_id, {"reason": "Superseded by reassessment"})
    aid = r["screen"]["assessment"]["assessment_id"]
    a = Assessment(id=aid, patient_id=p.id, seq=(prev.seq + 1 if prev else 1), result=r, created_by=u.username, created_at=utcnow())
    s.add(a)
    # All new research suggestions await independent clinician confirmation.
    from .clinical import news2
    from .tables import VitalSign
    m, ob = body.get("measurements") or {}, body.get("observations") or {}
    if any(m.get(k) is not None for k in ("hr", "rr", "sbp", "spo2", "temp")):
        temp = m.get("temp")
        if temp is not None and body.get("temperature_unit") == "F":
            temp = round((temp - 32) * 5 / 9, 1)
        v = {"hr": m.get("hr"), "sbp": m.get("sbp"), "dbp": m.get("dbp"), "rr": m.get("rr"), "spo2": m.get("spo2"), "temp": temp,
             "on_oxygen": None, "consciousness": {"alert": "alert", "voice": "voice", "pain": "pain", "unresponsive": "unresponsive"}.get(ob.get("consciousness"), "alert"),
             "pain": body.get("pain")}
        s.add(VitalSign(patient_id=p.id, taken_at=utcnow(), **v, news2=news2(v), recorded_by=u.username, source="charted"))
    if not p.diagnosis and body.get("complaint"):
        p.diagnosis = str(body["complaint"])[:200]
    p.cleared_assessment_id = None
    audit(s, u, "assessment", p.id, aid)
    return r


AUTO_REVIEWER = "DEMO-model1-auto"
AUTO_RATIONALE = "Accepted automatically: Model 1's safety screen found no reason for physician review (routine)."
RANGES = {"hr": (20, 250), "rr": (4, 70), "sbp": (40, 300), "dbp": (20, 200), "spo2": (50, 100)}


def validate_measurements(body: dict):
    """Vital signs must be physiologically possible (never negative, never zero)."""
    m = body.get("measurements") or {}
    for k, (lo, hi) in RANGES.items():
        v = m.get(k)
        if v is not None and (not isinstance(v, (int, float)) or not lo <= v <= hi):
            fail(422, f"{ {'hr': 'Heart rate', 'rr': 'Respiratory rate', 'sbp': 'Systolic BP', 'dbp': 'Diastolic BP', 'spo2': 'SpO2'}[k]} must be between {lo} and {hi}")
    t = m.get("temp")
    if t is not None:
        lo, hi = (86, 110) if body.get("temperature_unit") == "F" else (30, 43)
        if not isinstance(t, (int, float)) or not lo <= t <= hi:
            fail(422, f"Temperature must be between {lo} and {hi} °{body.get('temperature_unit') or 'C'}")
    if m.get("sbp") is not None and m.get("dbp") is not None and m["dbp"] >= m["sbp"]:
        fail(422, "Diastolic BP must be lower than systolic BP")
    pain = body.get("pain")
    if pain is not None and (not isinstance(pain, (int, float)) or not 0 <= pain <= 10):
        fail(422, "Pain score must be between 0 and 10")


def auto_accept(a: Assessment) -> bool:
    """A routine Model 1 result becomes the working triage level at once; anything flagged waits for a physician."""
    r = a.result
    lvl = r.get("suggested_level")
    if r["screen"]["action"] != "routine_clinician_review" or not lvl:
        return False
    a.review = fm.review_triage(r, AUTO_REVIEWER, int(lvl), AUTO_RATIONALE, True, False)
    a.reviewed_by, a.reviewed_at = "Model 1 (automatic)", utcnow()
    return True


def confirm(s: Session, u: User, p: Patient, assessment_id: str, level: int, rationale: str, flags: bool, escalation: bool) -> dict:
    a = latest_assessment(s, p.id)
    if a and a.id == assessment_id and a.review and a.reviewed_by == "Model 1 (automatic)":
        a.review = None  # a physician may still review/override an automatically accepted level
    if not a or a.id != assessment_id or a.review:
        fail(409, "Only the latest unconfirmed assessment can be confirmed")
    try:
        r = fm.review_triage(a.result, model_id(u.username), level, rationale, flags, escalation)
    except ValueError as e:
        fail(422, str(e))
    a.review, a.reviewed_by, a.reviewed_at = r, u.username, utcnow()
    audit(s, u, "assessment_confirmed", p.id, f"L{level}")
    return r


def validate_needs(kind, vent, iso):
    if kind != "icu" and (vent or iso):
        fail(422, "Ventilator and isolation allocation are modeled for ICU only")


def clear(s: Session, u: User, p: Patient, n) -> None:
    validate_needs(n.department, n.vent, n.isolation)
    a = latest_assessment(s, p.id)
    if active_transfer(s, p.id) or p.status not in ("waiting", "admitted"):
        fail(409, "Active transfer or invalid patient state")
    if not a or a.id != n.assessment_id or not a.review:
        fail(409, "Confirm the latest assessment first")
    g = clearance_gate(a)
    if g:
        fail(409, g)
    if p.pregnancy_status == "pregnant" and (p.gestation_weeks or 0) >= PREG_WEEKS_OBSTETRIC and not getattr(n, "obstetric_review", False):
        fail(409, f"Patient is {p.gestation_weeks} weeks pregnant: an obstetric review must be documented before transfer clearance "
                  "(fetal monitoring and an obstetric-capable destination may be needed)")
    if p.status == "admitted" and (p.department_kind, p.specialty, p.needs_vent, p.needs_isolation, p.needs_advanced) != \
            (n.department, n.specialty, n.vent, n.isolation, n.advanced):
        fail(409, "Resource needs of an admitted patient must match the current allocation")
    p.department_kind, p.specialty, p.needs_vent, p.needs_isolation, p.needs_advanced = n.department, n.specialty, n.vent, n.isolation, n.advanced
    p.cleared_assessment_id = a.id
    audit(s, u, "transfer_clearance", p.id, a.id)


def _occupy(s, p: Patient, hospital_id, bed: Bed, vent: Ventilator | None, reason: str):
    bed.status, bed.patient_id = "occupied", p.id
    if vent:
        vent.patient_id, vent.reserved_transfer_id = p.id, None
    s.add(Allocation(patient_id=p.id, hospital_id=hospital_id, bed_id=bed.id, ventilator_id=vent.id if vent else None,
                     started_at=utcnow(), start_reason=reason))


def _release(s, p: Patient, reason: str):
    """Release the patient's exact tracked resources (bed + ventilator) and close the allocation."""
    s.execute(update(Bed).where(Bed.patient_id == p.id, Bed.status == "occupied").values(status="out_of_service", unavailable_reason="cleaning", patient_id=None))
    s.execute(update(Ventilator).where(Ventilator.patient_id == p.id).values(patient_id=None))
    for al in s.execute(select(Allocation).where(Allocation.patient_id == p.id, Allocation.ended_at.is_(None))).scalars():
        al.ended_at, al.end_reason = utcnow(), reason


def _staff_id(s: Session, u: User):
    from .tables import Account
    a = s.get(Account, u.username)
    return a.staff_id if a else None


def admit(s: Session, u: User, p: Patient, n, bed_id: int | None = None) -> dict:
    if u.role != "clinician":
        fail(403, "A physician must authorize local admission and select clinical requirements")
    validate_needs(n.department, n.vent, n.isolation)
    lock_hospitals(s, p.hospital_id)
    s.refresh(p)
    a = latest_assessment(s, p.id)
    if p.status != "waiting" or active_transfer(s, p.id) or not a or not a.review or a.reviewed_by == "Model 1 (automatic)":
        fail(409, "A waiting patient with a human-confirmed assessment and no active transfer is required")
    reasons = fit_reasons(s, p.hospital_id, n.department, n.specialty, n.vent, n.isolation)
    if reasons:
        fail(409, "; ".join(reasons))
    d = department(s, p.hospital_id, n.department)
    if bed_id is not None:
        bed = s.get(Bed, bed_id)
        room = s.get(Room, bed.room_id) if bed else None
        if not bed or room.department_id != d.id or bed.status != "available" or (n.isolation and not room.isolation):
            fail(409, "Selected bed is not available for this requirement")
    else:
        bed = free_bed(s, d, n.isolation)
    vent = free_ventilator(s, p.hospital_id) if n.vent else None
    p.department_kind, p.specialty, p.needs_vent, p.needs_isolation, p.needs_advanced = n.department, n.specialty, n.vent, n.isolation, n.advanced
    from .ed_encounters import close
    close(s,p,u.username,"admit")
    _occupy(s, p, p.hospital_id, bed, vent, "admission")
    p.status, p.admitted_at, p.cleared_assessment_id = "admitted", utcnow(), None
    from .clinical import on_admitted
    on_admitted(s, p, u.username, prefer_staff_id=_staff_id(s, u))
    touch(s, p.hospital_id, n.department)
    audit(s, u, "admitted", p.id, f"bed {bed.label}" + (f", {vent.code}" if vent else ""))
    return {"bed": bed.label, "ventilator": vent.code if vent else None}


def discharge(s: Session, u: User, p: Patient):
    lock_hospitals(s, p.hospital_id)
    s.refresh(p)
    if p.status != "admitted" or active_transfer(s, p.id):
        fail(409, "An admitted patient without an active transfer is required")
    _release(s, p, "discharge")
    from .clinical import on_left
    on_left(s, p, u.username, "discharge")
    p.status, p.discharged_at, p.cleared_assessment_id = "discharged", utcnow(), None
    touch(s, p.hospital_id, p.department_kind)
    audit(s, u, "discharged", p.id)


def candidates(s: Session, p: Patient) -> list[dict]:
    if not is_cleared(s, p) or p.status not in ("waiting", "admitted"):
        fail(409, "Independent clinician transfer clearance is required")
    threshold = setting(s, "ranking_peak_threshold")
    amb = compatible_ambulances(s, p.hospital_id, p.needs_advanced, p.needs_vent, p.needs_isolation)
    out = []
    for h in s.execute(select(Hospital).where(Hospital.id != p.hospital_id, Hospital.active.is_(True)).order_by(Hospital.id)).scalars():
        reasons = fit_reasons(s, h.id, p.department_kind, p.specialty, p.needs_vent, p.needs_isolation)
        minutes = route_minutes(s, p.hospital_id, h.id)
        if minutes is None:
            reasons.append("No route estimate")
        if not amb:
            reasons.append("No compatible ambulance at origin")
        f = forecasting.for_ranking(s, h.id, p.department_kind)
        peak = f.get("peak")
        penalty = round(max(0.0, peak - threshold), 2) if peak is not None else None
        st = dept_state(s, department(s, h.id, p.department_kind))
        out.append({"id": h.id, "name": h.name, "short_name": h.short_name, "eligible": not reasons, "reasons": reasons,
                    "minutes": minutes, "peak": peak, "forecast_status": f["status"], "forecast_computed_at": f.get("computed_at"),
                    "penalty": penalty, "score": round(minutes + penalty, 2) if minutes is not None and penalty is not None else None,
                    "available": st["available"], "staffed": st["staffed"], "occupied": st["occupied"], "threshold": threshold})
    # Hard constraints first; a missing forecast is never treated as low risk (ranked after forecast-available).
    out.sort(key=lambda c: (not c["eligible"], c["score"] is None, c["score"] if c["score"] is not None else (c["minutes"] or 9999), c["id"]))
    for i, c in enumerate(out):
        c["rank"] = i + 1 if c["eligible"] else None
    return out


def request_transfer(s: Session, u: User, p: Patient, destination: str) -> Transfer:
    if not is_cleared(s, p) or active_transfer(s, p.id) or p.status not in ("waiting", "admitted"):
        fail(409, "Current clearance and no active transfer are required")
    if destination == p.hospital_id or not s.get(Hospital, destination):
        fail(422, "Choose a different, existing hospital")
    ranking = next((c for c in candidates(s, p) if c["id"] == destination), None)
    if not ranking or not ranking["eligible"]:
        fail(409, "; ".join(ranking["reasons"] if ranking else ["Not eligible"]))
    a = latest_assessment(s, p.id)
    now = utcnow()
    t = Transfer(id="TR-" + secrets.token_hex(5), patient_id=p.id, origin=p.hospital_id, destination=destination,
                 assessment_id=p.cleared_assessment_id, confirmed_level=a.review["confirmed_level"], state="requested",
                 department_kind=p.department_kind, specialty=p.specialty, needs_vent=p.needs_vent,
                 needs_isolation=p.needs_isolation, needs_advanced=p.needs_advanced, ranking=ranking,
                 requested_by=u.username, created_at=now, updated_at=now)
    s.add(t)
    audit(s, u, "transfer_requested", t.id, f"{p.id} -> {destination} (rank {ranking['rank']}, cost {ranking['score']})")
    return t


def _release_reservation(s: Session, t: Transfer):
    if t.bed_id:
        s.execute(update(Bed).where(Bed.id == t.bed_id, Bed.status == "reserved").values(status="available", patient_id=None))
    s.execute(update(Ventilator).where(Ventilator.reserved_transfer_id == t.id).values(reserved_transfer_id=None))
    if t.ambulance_id:
        s.execute(update(Ambulance).where(Ambulance.id == t.ambulance_id, Ambulance.status == "reserved").values(status="available"))


def act(s: Session, u: User, tid: str, action: str, reason: str = "", recheck: bool = False) -> Transfer:
    """Compatibility wrapper: the v0.8 state machine lives in transfers.act."""
    from types import SimpleNamespace
    from . import transfers
    return transfers.act(s, u, tid, action, SimpleNamespace(reason=reason, recheck=recheck))


def expire(s: Session, t: Transfer, actor="system"):
    from . import transfers
    transfers.expire(s, t, actor)


def expire_due(s: Session) -> int:
    due = s.execute(select(Transfer).where(Transfer.state == "accepted", Transfer.reserved_until < utcnow())).scalars().all()
    for t in due:
        lock_hospitals(s, t.origin, t.destination)
        s.refresh(t)
        if t.state == "accepted":
            expire(s, t)
    return len(due)
