"""Inter-hospital transfer module endpoints (v0.8): eligibility review, role queues, preparation tasks, bed readiness."""
from datetime import timedelta
from typing import Literal
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, or_
from . import config, transfers, workflow
from .db import transaction, utcnow, aware
from .security import User, current_user, require, fail, patient_scope, restricted_unit
from .permissions import allow, can, need
from .access_policy import review_summary
from .inventory import dept_state
from .tables import (Patient, Transfer, TransferReview, TransferTask, Ambulance, AmbulanceTrip, Alert, Bed, Room, Department, Hospital,
                     Staff)

api = APIRouter(prefix="/api")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _patient(s, pid, u) -> Patient:
    p = s.get(Patient, pid) or fail(404, "Patient not found")
    patient_scope(s, u, p)
    return p


class ReviewStart(Strict):
    initiation: Literal["predicted_overload", "current_overload", "medical_necessity", "outbreak"]
    reason: str = Field(default="", max_length=500)


class NurseIn(Strict):
    summary: str = Field(min_length=1, max_length=2000)


class DecisionIn(Strict):
    suitable: bool
    rationale: str = Field(max_length=2000)
    assessment_id: str | None = None
    department: Literal["general", "icu"] = "general"
    specialty: str = "general_medicine"
    vent: bool = False
    isolation: bool = False
    advanced: bool = False
    obstetric_review: bool = False
    receiving_care: str = Field(default="", max_length=300)
    transport_level: Literal["bls", "als", "critical_care"] | None = None
    escort: str = Field(default="", max_length=100)
    risks: str = Field(default="", max_length=500)


class ReasonIn(Strict):
    reason: str = Field(default="", max_length=500)


@api.get("/patients/{pid}/transfer-review")
def review_get(pid: str, u: User = Depends(allow("patient.record"))):
    with transaction() as s:
        p = _patient(s, pid, u)
        last = s.execute(select(TransferReview).where(TransferReview.patient_id == pid).order_by(TransferReview.id.desc()).limit(1)).scalar_one_or_none()
        a = workflow.latest_assessment(s, pid)
        valid = transfers.setting(s, "review_obs_valid_minutes")
        return {"review": review_summary(transfers.review_dict(last),u), "cleared": workflow.is_cleared(s, p),
                "current_review": review_summary(transfers.review_dict(transfers.suitable_review(s, p)),u),
                "latest_assessment": {"id": a.id, "at": aware(a.created_at).isoformat(), "confirmed": bool(a.review),
                                      "fresh": (utcnow() - aware(a.created_at)).total_seconds() <= valid * 60} if a else None,
                "obs_valid_minutes": valid, "clearance_block": workflow.clearance_problem(s, p),
                "active_transfer": bool(workflow.active_transfer(s, pid))}


@api.post("/patients/{pid}/transfer-review")
def review_start(pid: str, b: ReviewStart, u: User = Depends(allow("transfer.review.start"))):
    with transaction() as s:
        return review_summary(transfers.review_dict(transfers.start_review(s, u, _patient(s, pid, u), b.initiation, b.reason)),u)


@api.post("/patients/{pid}/transfer-review/nurse")
def review_nurse(pid: str, b: NurseIn, u: User = Depends(allow("transfer.review.nurse"))):
    with transaction() as s:
        return transfers.review_dict(transfers.nurse_complete(s, u, _patient(s, pid, u), b.summary))


@api.post("/patients/{pid}/transfer-review/decision")
def review_decision(pid: str, b: DecisionIn, u: User = Depends(allow("transfer.review.decide"))):
    if b.specialty not in config.SPECIALTIES:
        fail(422, "Unknown specialty")
    if b.suitable and not b.assessment_id:
        fail(422, "assessment_id is required")
    with transaction() as s:
        return transfers.review_dict(transfers.decide(s, u, _patient(s, pid, u), b))


@api.post("/patients/{pid}/transfer-review/cancel")
def review_cancel(pid: str, b: ReasonIn, u: User = Depends(allow("transfer.review.start"))):
    with transaction() as s:
        transfers.cancel_review(s, u, _patient(s, pid, u), b.reason)
        return {"ok": True}


class TaskDone(Strict):
    note: str = Field(default="", max_length=300)


@api.post("/transfer-tasks/{task_id}/done")
def task_done(task_id: int, b: TaskDone, u: User = Depends(allow("transfer.task"))):
    with transaction() as s:
        k = transfers.complete_task(s, u, task_id, b.note)
        return {"ok": True, "id": k.id}


@api.post("/beds/{bed_id}/ready")
def bed_ready(bed_id: int, u: User = Depends(allow("beds.status"))):
    with transaction() as s:
        transfers.bed_ready(s, u, bed_id)
        return {"ok": True}


@api.get("/transfer-center")
def center(u: User = Depends(allow("transfer.view"))):
    """One queue per role: transfers that involve the user's hospital, with the next permitted actions for this user,
    open eligibility reviews, this role's preparation tasks and (for transport roles) the ambulance fleet."""
    from .routes import _transfer_dict
    hid = u.hospital_id
    with transaction() as s:
        since = utcnow() - timedelta(hours=24)
        q = select(Transfer).where(or_(Transfer.state.in_(workflow.ACTIVE),
                                       (Transfer.state == "arrived") & Transfer.ambulance_returned.is_(False),
                                       Transfer.updated_at >= since))
        if hid:
            q = q.where(or_(Transfer.origin == hid, Transfer.destination == hid))
        elif u.role not in ("regional", "admin"):
            fail(403, "Not permitted")
        need(u, "transfer.view")
        rows = []
        for t in s.execute(q.order_by(Transfer.updated_at.desc()).limit(200)).scalars():
            if not transfers.transfer_visible(s, t, u):
                continue
            d = _transfer_dict(s, t, u)
            d["direction"] = "outgoing" if t.origin == hid else "incoming" if t.destination == hid else "network"
            d["my_turn"] = bool(d["next_actions"]) or any(k["mine"] and k["status"] == "open" for k in d["tasks"])
            if u.role == "regional" or u.role == "admin":
                d["patient_id"] = None  # network view: no patient identifiers
            rows.append(d)
        reviews = []
        if hid and (can(u, "transfer.review.start") or can(u, "transfer.review.nurse")):
            rq = select(TransferReview, Patient).join(Patient, Patient.id == TransferReview.patient_id).where(
                TransferReview.hospital_id == hid, Patient.hospital_id == hid,
                or_(TransferReview.status.in_(transfers.OPEN_REVIEW), TransferReview.decided_at >= since))
            kind = restricted_unit(s, u)
            if kind:
                rq = rq.where(or_(Patient.status != "admitted", Patient.department_kind == kind))
            for r, p in s.execute(rq.order_by(TransferReview.id.desc()).limit(100)).all():
                item = review_summary(transfers.review_dict(r),u) | {"patient_name": p.id if u.role in ("manager","coordinator") else p.full_name, "mrn": p.mrn, "department_kind": p.department_kind,
                                                   "patient_status": p.status}
                item["ready_to_request"] = r.status == "suitable" and transfers.suitable_review(s, p) is not None and not workflow.active_transfer(s, p.id)
                item["my_turn"] = (r.status == "awaiting_nurse" and can(u, "transfer.review.nurse")) \
                    or (r.status == "awaiting_physician" and can(u, "transfer.review.decide")) \
                    or (item["ready_to_request"] and can(u, "transfer.request"))
                reviews.append(item)
        fleet = []
        if hid and (can(u, "transfer.dispatch") or can(u, "transfer.depart") or can(u, "fleet.status")):
            for a in s.execute(select(Ambulance).where(Ambulance.hospital_id == hid).order_by(Ambulance.id)).scalars():
                trip = s.execute(select(AmbulanceTrip).where(AmbulanceTrip.ambulance_id == a.id, AmbulanceTrip.status.in_(("assigned", "en_route", "arrived")))
                                 .order_by(AmbulanceTrip.id.desc()).limit(1)).scalar_one_or_none()
                if u.role == "transport" and (not trip or not transfers.transport_visible(s, s.get(Transfer, trip.transfer_id), u)):
                    continue
                fleet.append({"id": a.id, "call_sign": a.call_sign, "status": a.status, "advanced": a.advanced, "vent_capable": a.vent_capable,
                              "isolation_capable": a.isolation_capable, "transfer_id": trip.transfer_id if trip else None})
        crew_options = [{"staff_id": a.staff_id, "username": a.username} for a in transfers.eligible_transport_accounts(s, hid)] if hid and can(u, "transfer.dispatch") else []
        return {"role": u.role, "hospital_id": hid, "transfers": rows, "reviews": reviews, "ambulances": fleet, "crew_options": crew_options,
                "counts": {"my_turn": sum(1 for r in rows if r["my_turn"]) + sum(1 for r in reviews if r["my_turn"]),
                           "active": sum(1 for r in rows if r["state"] in workflow.ACTIVE)}}


@api.get("/transfer-center/operational-review")
def operational_review(u: User = Depends(allow("transfer.operational_review"))):
    """Capacity warnings start an operational review of candidate patients. Nothing is moved automatically, and the list
    is not a ranking of who should go: the physician decides suitability for each nominated patient."""
    hid = u.hospital_id
    with transaction() as s:
        alerts = [{"kind": a.kind, "level": a.level, "basis": a.basis, "message": a.message, "opened_at": aware(a.opened_at).isoformat()}
                  for a in s.execute(select(Alert).where(Alert.hospital_id == hid, Alert.closed_at.is_(None))).scalars()]
        kinds = {a["kind"] for a in alerts} or {"general", "icu"}
        unit = restricted_unit(s, u)
        if unit:
            kinds &= {unit}
        busy = {r.patient_id for r in s.execute(select(TransferReview).where(TransferReview.hospital_id == hid,
                                                                            TransferReview.status.in_(transfers.OPEN_REVIEW))).scalars()}
        busy |= {t.patient_id for t in s.execute(select(Transfer).where(Transfer.origin == hid, Transfer.state.in_(workflow.ACTIVE))).scalars()}
        pts = []
        for p in s.execute(select(Patient).where(Patient.hospital_id == hid, Patient.status == "admitted", Patient.department_kind.in_(kinds))
                           .order_by(Patient.department_kind, Patient.admitted_at).limit(400)).scalars():
            if p.id in busy:
                continue
            a = workflow.latest_assessment(s, p.id)
            att = s.get(Staff, p.attending_staff_id) if p.attending_staff_id else None
            pts.append({"id": p.id, "name": p.id if u.role in ("manager","coordinator") else p.full_name, "mrn": p.mrn, "department_kind": p.department_kind, "specialty": p.specialty,
                        "needs_vent": p.needs_vent, "needs_isolation": p.needs_isolation,
                        "confirmed_level": a.review["confirmed_level"] if a and a.review else None,
                        "admitted_at": aware(p.admitted_at).isoformat() if p.admitted_at else None,
                        "attending": att.display_name if att else None})
        return {"alerts": alerts, "patients": pts[:150], "total": len(pts),
                "note": "A capacity warning starts a review only. Each nominated patient needs a nurse reassessment and a physician decision."}


@api.get("/bed-board")
def bed_board(u: User = Depends(allow("beds.board"))):
    hid = u.hospital_id
    with transaction() as s:
        beds = s.execute(select(Bed, Room, Department).join(Room, Room.id == Bed.room_id).join(Department, Department.id == Room.department_id)
                         .where(Department.hospital_id == hid).order_by(Department.kind, Room.id, Bed.id)).all()
        cleaning = [{"id": b.id, "label": b.label, "room": r.label, "department": d.kind}
                    for b, r, d in beds if b.status == "out_of_service" and b.unavailable_reason == "cleaning"]
        incoming = []
        for t in s.execute(select(Transfer).where(Transfer.destination == hid, Transfer.state.in_(("requested", "accepted", "in_transit")))).scalars():
            bed = s.get(Bed, t.bed_id) if t.bed_id else None
            incoming.append({"transfer_id": t.id, "state": t.state, "review_status": t.review_status, "department": t.department_kind,
                             "bed": bed.label if bed else None, "isolation": t.needs_isolation, "ventilator": t.needs_vent,
                             "origin": t.origin, "patient_name": t.id})
        summary = {}
        for b, r, d in beds:
            k = summary.setdefault(d.kind, {"available": 0, "occupied": 0, "reserved": 0, "cleaning": 0, "unavailable": 0})
            if b.status == "out_of_service":
                k["cleaning" if b.unavailable_reason == "cleaning" else "unavailable"] += 1
            else:
                k[b.status] += 1
        for d in s.execute(select(Department).where(Department.hospital_id == hid)).scalars():
            st = dept_state(s, d)
            k = summary.setdefault(d.kind, {"available": 0, "occupied": 0, "reserved": 0, "cleaning": 0, "unavailable": 0})
            k.update(free_physical=st["free_physical"], admission_ready=st["available"] if not st["stale"] else 0,
                     staffed_headroom=st["available"], staffed=st["staffed"], stale=st["stale"])
        return {"summary": summary, "cleaning": cleaning, "incoming": incoming}
