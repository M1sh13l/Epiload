"""Inter-hospital transfer module (v0.8).

Extends the v0.7 transfer workflow (clearance, Model 3 ranking, transactional reservation, recheck, departure, arrival,
ambulance return) into a role-based process:

  capacity warning / medical necessity / outbreak
    -> transfer eligibility review: nurse reassessment task -> physician decision (rationale, required receiving care,
       transport level, escort, risks)                         [AI gives decision support only]
    -> request to a ranked, eligible hospital (Model 3 with live inventory and Model 2 forecasts)
    -> receiving physician: clinical accept / request information / decline
    -> receiving coordinator or bed manager: operational confirmation = transactional bed (+ventilator) reservation
    -> preparation: role tasks, dispatcher assigns ambulance + crew, predeparture physician recheck
    -> departure (blocked while any requirement is unmet) -> in-transit reports, contingencies
    -> arrival: identity + handover confirmed, reservation becomes allocation -> ambulance return (tracked separately)

Every state change runs in one transaction under per-hospital locks, writes a transfer_event row (also the idempotency
record) and an audit row, and refreshes capacity/alerts (touch) so Model 2 and Model 3 see the new state.
AI never authorizes or executes a transfer: every step above is a human action."""
from datetime import timedelta
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from .db import utcnow, aware, lock_hospitals
from .security import fail, User, account_staff_valid, restricted_unit
from .permissions import can, need, PERMISSIONS
from .tables import (Patient, Transfer, Bed, Ventilator, Ambulance, Hospital, Room, TransferReview, TransferTask, TransferEvent,
                     AmbulanceTrip, ClinicalOrder, Assessment, Account, TransportAssignment)
from .inventory import department, dept_state, fit_reasons, free_bed, free_ventilator, compatible_ambulances, touch, audit, setting, route_minutes
from . import workflow

INITIATIONS = ("predicted_overload", "current_overload", "medical_necessity", "outbreak")
TRANSPORT_LEVELS = ("bls", "als", "critical_care")
OPEN_REVIEW = ("awaiting_nurse", "awaiting_physician")

# action -> (hospital side that owns it, required permission, permitted transfer states)
PERMS = {
    "clinical_accept": ("destination", "transfer.clinical_accept", ("requested",)),
    "request_info": ("destination", "transfer.clinical_accept", ("requested",)),
    "provide_info": ("origin", "transfer.provide_info", ("requested",)),
    "decline": ("destination", "transfer.decline", ("requested",)),
    "accept": ("destination", "transfer.confirm_bed", ("requested",)),  # operational confirmation + reservation
    "assign_transport": ("origin", "transfer.dispatch", ("accepted",)),
    "assign_crew": ("origin", "transfer.dispatch", ("accepted", "in_transit")),
    "clinical_recheck": ("origin", "transfer.recheck", ("accepted",)),
    "clinical_hold": ("origin", "transfer.hold", ("requested", "accepted")),
    "cancel": ("origin", "transfer.cancel", ("requested", "accepted")),
    "depart": ("origin", "transfer.depart", ("accepted",)),
    "transit_update": ("origin", "transfer.transit_update", ("in_transit",)),
    "swap_ambulance": ("origin", "transfer.dispatch", ("in_transit",)),
    "divert": ("origin", "transfer.reroute", ("in_transit",)),
    "return_to_origin": ("origin", "transfer.reroute", ("in_transit",)),
    "arrive": ("destination", "transfer.arrive", ("in_transit",)),
    "return": ("origin", "transfer.dispatch", ("arrived",)),
}
LABELS = {"clinical_accept": "Clinically accept", "request_info": "Request more information", "provide_info": "Send information",
          "decline": "Decline", "accept": "Confirm bed and reserve", "assign_transport": "Assign ambulance and crew",
          "assign_crew": "Assign / replace reporting employee", "clinical_recheck": "Predeparture recheck", "clinical_hold": "Clinical hold", "cancel": "Cancel transfer",
          "depart": "Confirm departure", "transit_update": "Report transport update", "swap_ambulance": "Replace ambulance",
          "divert": "Divert to another hospital", "return_to_origin": "Return to sending hospital", "arrive": "Confirm arrival and handover",
          "return": "Ambulance back at base"}


def event(s: Session, t: Transfer, kind: str, actor: str, hospital_id=None, detail: dict | None = None, key: str | None = None):
    s.add(TransferEvent(transfer_id=t.id, kind=kind, actor=actor, hospital_id=hospital_id, detail=detail or {},
                        idempotency_key=key, created_at=utcnow()))


# ------------------------------------------------------------------ eligibility review
def open_review(s: Session, pid: str) -> TransferReview | None:
    return s.execute(select(TransferReview).where(TransferReview.patient_id == pid, TransferReview.status.in_(OPEN_REVIEW))
                     .order_by(TransferReview.id.desc()).limit(1)).scalar_one_or_none()


def suitable_review(s: Session, p: Patient) -> TransferReview | None:
    """The physician decision that backs the patient's current clearance (None if clearance is not current)."""
    if not workflow.is_cleared(s, p):
        return None
    return s.execute(select(TransferReview).where(TransferReview.patient_id == p.id, TransferReview.status == "suitable",
                                                  TransferReview.assessment_id == p.cleared_assessment_id)
                     .order_by(TransferReview.id.desc()).limit(1)).scalar_one_or_none()


def start_review(s: Session, u: User, p: Patient, initiation: str, reason: str) -> TransferReview:
    need(u, "transfer.review.start")
    if initiation not in INITIATIONS:
        fail(422, "Unknown initiation reason")
    if p.status not in ("waiting", "admitted"):
        fail(409, "Only waiting or admitted patients can be reviewed for transfer")
    if workflow.active_transfer(s, p.id):
        fail(409, "The patient already has an active transfer")
    if open_review(s, p.id):
        fail(409, "A transfer review is already open for this patient")
    now = utcnow()
    r = TransferReview(patient_id=p.id, hospital_id=p.hospital_id, initiation=initiation, reason=reason.strip()[:500],
                       status="awaiting_nurse", started_by=u.username, started_at=now)
    task = ClinicalOrder(patient_id=p.id, category="nursing", status="new", ordered_by=u.username, ordered_at=now,
                         description="Transfer review: reassess observations and care needs", due_at=now + timedelta(minutes=30))
    s.add_all([r, task])
    s.flush()
    r.nurse_task_id = task.id
    audit(s, u, "transfer_review_started", p.id, f"{initiation}: {reason[:120]}")
    return r


def nurse_complete(s: Session, u: User, p: Patient, summary: str) -> TransferReview:
    need(u, "transfer.review.nurse")
    r = open_review(s, p.id)
    if not r or r.status != "awaiting_nurse":
        fail(409, "No transfer review is waiting for the nurse reassessment")
    if len(summary.strip()) < 5:
        fail(422, "Summarise the current condition and care requirements")
    a = workflow.latest_assessment(s, p.id)
    valid = setting(s, "review_obs_valid_minutes")
    if not a or (aware(a.created_at) < aware(r.started_at) and (utcnow() - aware(a.created_at)).total_seconds() > valid * 60):
        fail(409, f"Record updated observations first (the latest assessment is older than {valid:.0f} minutes)")
    now = utcnow()
    r.nurse_by, r.nurse_at, r.nurse_summary, r.assessment_id, r.status = u.username, now, summary.strip(), a.id, "awaiting_physician"
    if r.nurse_task_id:
        s.execute(update(ClinicalOrder).where(ClinicalOrder.id == r.nurse_task_id, ClinicalOrder.status.in_(("new", "acknowledged")))
                  .values(status="completed", completed_by=u.username, completed_at=now))
    audit(s, u, "transfer_review_nurse", p.id, a.id)
    return r


def decide(s: Session, u: User, p: Patient, b) -> TransferReview:
    """Physician decision. Suitability is a clinical judgement; the triage level is an input, never the eligibility rule."""
    need(u, "transfer.review.decide")
    if b.suitable:
        workflow.clear(s, u, p, b)  # clinical safety gates first (confirmed, stable, not L1, not escalated, obstetric review)
    r = open_review(s, p.id)
    if not r:
        fail(409, "Start a transfer review first (the nurse reassessment is part of it)")
    if r.status != "awaiting_physician":
        fail(409, "Waiting for the nurse reassessment")
    latest = workflow.latest_assessment(s, p.id)
    if not latest or latest.id != r.assessment_id:
        fail(409, "Observations changed after the nurse reassessment; the nurse must update the review")
    if len((b.rationale or "").strip()) < 5:
        fail(422, "Record the clinical rationale")
    if b.suitable:
        if not (b.receiving_care or "").strip():
            fail(422, "Record the care the receiving hospital must provide")
        if b.transport_level not in TRANSPORT_LEVELS:
            fail(422, "Choose the transport level")
        if b.transport_level != "bls":
            p.needs_advanced = True
    else:
        p.cleared_assessment_id = None
    r.status = "suitable" if b.suitable else "not_suitable"
    r.decided_by, r.decided_at, r.rationale = u.username, utcnow(), b.rationale.strip()
    r.receiving_care, r.transport_level = (b.receiving_care or "").strip()[:300] or None, b.transport_level if b.suitable else None
    r.escort, r.risks = (b.escort or "").strip()[:100] or None, (b.risks or "").strip()[:500] or None
    audit(s, u, "transfer_review_decided", p.id, r.status)
    return r


def cancel_review(s: Session, u: User, p: Patient, reason: str):
    r = open_review(s, p.id)
    if not r:
        fail(409, "No open transfer review")
    need(u, "transfer.review.start")
    r.status, r.rationale = "cancelled", reason.strip()[:500] or "Cancelled"
    if r.nurse_task_id:
        s.execute(update(ClinicalOrder).where(ClinicalOrder.id == r.nurse_task_id, ClinicalOrder.status.in_(("new", "acknowledged")))
                  .values(status="cancelled", completed_by=u.username, completed_at=utcnow()))
    audit(s, u, "transfer_review_cancelled", p.id)


def review_dict(r: TransferReview | None) -> dict | None:
    if not r:
        return None
    iso = lambda x: aware(x).isoformat() if x else None
    return {"id": r.id, "patient_id": r.patient_id, "initiation": r.initiation, "reason": r.reason, "status": r.status,
            "started_by": r.started_by, "started_at": iso(r.started_at), "nurse_by": r.nurse_by, "nurse_at": iso(r.nurse_at),
            "nurse_summary": r.nurse_summary, "assessment_id": r.assessment_id, "decided_by": r.decided_by, "decided_at": iso(r.decided_at),
            "rationale": r.rationale, "receiving_care": r.receiving_care, "transport_level": r.transport_level,
            "escort": r.escort, "risks": r.risks}


# ------------------------------------------------------------------ request
def request(s: Session, u: User, p: Patient, destination: str) -> Transfer:
    r = suitable_review(s, p)
    if workflow.is_cleared(s, p) and not r:
        fail(409, "A completed transfer review (nurse reassessment and physician decision) is required")
    t = workflow.request_transfer(s, u, p, destination)
    t.review_id, t.initiation, t.review_status = r.id, r.initiation, "pending_review"
    s.flush()
    event(s, t, "requested", u.username, u.hospital_id, {"destination": destination, "rank": t.ranking.get("rank"), "initiation": r.initiation})
    return t


# ------------------------------------------------------------------ helpers
def _owner(t: Transfer, action: str) -> str:
    if action == "arrive" and t.outcome == "returning_to_origin":
        return t.origin
    return t.destination if PERMS[action][0] == "destination" else t.origin


def _trip(s: Session, t: Transfer) -> AmbulanceTrip | None:
    return s.execute(select(AmbulanceTrip).where(AmbulanceTrip.transfer_id == t.id)).scalar_one_or_none()


def eligible_transport_accounts(s, hospital_id):
    """Only approved active, staff-linked accounts in the sending hospital."""
    return [a for a in s.scalars(select(Account).where(
        Account.hospital_id == hospital_id, Account.role == "transport",
        Account.active.is_(True), Account.approval_status == "approved").order_by(Account.username))
        if account_staff_valid(s, a)]


def assigned_account(s, t, trip=None):
    trip = trip if trip is not None else _trip(s, t)
    link = s.get(TransportAssignment, trip.id) if trip else None
    if not link:
        return None
    return next((a for a in eligible_transport_accounts(s, t.origin) if a.staff_id == link.staff_id), None)


def transport_visible(s, t, u):
    if u.role != "transport":
        return True
    a = assigned_account(s, t)
    return bool(a and u.hospital_id == t.origin and u.staff_id == a.staff_id and u.username == a.username)


def select_transport_account(s, t, staff_id):
    accounts = eligible_transport_accounts(s, t.origin)
    if staff_id is None:
        if len(accounts) != 1:
            fail(422, "Select an authorised transport employee from the sending hospital")
        return accounts[0]
    a = next((a for a in accounts if a.staff_id == staff_id), None)
    if not a:
        fail(422, "Selected transport employee is not eligible at the sending hospital")
    return a


def bind_transport(s, trip, a, u):
    s.flush()  # new trip needs its persistent primary key
    link = s.get(TransportAssignment, trip.id)
    if link:
        link.staff_id, link.assigned_by, link.assigned_at = a.staff_id, u.username, utcnow()
    else:
        s.add(TransportAssignment(trip_id=trip.id, staff_id=a.staff_id, assigned_by=u.username, assigned_at=utcnow()))


def clinical_transfer_visible(s, t, u):
    """Referral unit is the requested department at destination, current unit at origin."""
    if u.role not in ("nurse", "clinician"):
        return True
    kind = restricted_unit(s, u)
    if not kind:
        return True
    p = s.get(Patient, t.patient_id)
    if u.hospital_id == t.origin and t.state in ("requested", "accepted") and p and p.hospital_id == t.origin:
        return p.status != "admitted" or p.department_kind == kind
    return t.department_kind == kind


def transfer_visible(s, t, u):
    return transport_visible(s, t, u) and clinical_transfer_visible(s, t, u)


def _cancel_tasks(s: Session, t: Transfer, hospital_id: str | None = None):
    q = update(TransferTask).where(TransferTask.transfer_id == t.id, TransferTask.status == "open")
    if hospital_id:
        q = q.where(TransferTask.hospital_id == hospital_id)
    s.execute(q.values(status="cancelled"))


def _release_all(s: Session, t: Transfer):
    """Release every pre-departure reservation (bed, ventilator, ambulance) and close open tasks and the trip."""
    workflow._release_reservation(s, t)
    _cancel_tasks(s, t)
    trip = _trip(s, t)
    if trip and trip.status == "assigned":
        trip.status = "aborted"
    touch(s, t.destination, t.department_kind)


def _reserve_at(s: Session, t: Transfer, p: Patient, hospital_id: str):
    reasons = fit_reasons(s, hospital_id, t.department_kind, t.specialty, t.needs_vent, t.needs_isolation)
    if reasons:
        fail(409, "; ".join(reasons))
    bed = free_bed(s, department(s, hospital_id, t.department_kind), t.needs_isolation)
    if not bed:
        fail(409, "No free bed")
    bed.status, bed.patient_id = "reserved", p.id
    if t.needs_vent:
        free_ventilator(s, hospital_id).reserved_transfer_id = t.id
    t.bed_id = bed.id
    return bed


def _create_tasks(s: Session, t: Transfer, bed: Bed):
    equip = "monitor, oxygen" + (", transport ventilator" if t.needs_vent else "") + (", isolation precautions" if t.needs_isolation else "")
    for hid, role, title, mandatory in (
            (t.origin, "nurse", "Prepare patient: documents, medications, belongings, lines and drains secured", True),
            (t.origin, "resource_officer", f"Check transport equipment ({equip})", True),
            (t.destination, "bed_manager", f"Prepare receiving bed {bed.label}", True),
            (t.destination, "clinician", "Receiving team briefed on the incoming patient", False)):
        s.add(TransferTask(transfer_id=t.id, hospital_id=hid, role=role, title=title, mandatory=mandatory, status="open"))


def departure_blockers(s: Session, t: Transfer) -> list[str]:
    """Every unmet departure requirement, in plain language (empty list = departure allowed)."""
    if t.state != "accepted":
        return ["The transfer is not confirmed by the receiving hospital"]
    now, out = utcnow(), []
    p = s.get(Patient, t.patient_id)
    if t.reserved_until and aware(t.reserved_until) < now:
        out.append("The reservation has expired")
    if not (workflow.is_cleared(s, p) and p.cleared_assessment_id == t.assessment_id):
        out.append("Clinical clearance is no longer current (new assessment or clinical hold)")
    valid = setting(s, "recheck_valid_minutes")
    if not t.recheck_at or (now - aware(t.recheck_at)).total_seconds() > valid * 60:
        out.append(f"Predeparture physician recheck (valid {valid:.0f} min) is missing")
    trip = _trip(s, t)
    if not trip or trip.status != "assigned":
        out.append("Ambulance and crew are not assigned")
    else:
        if not assigned_account(s, t, trip):
            out.append("Authorised transport employee is not assigned")
        amb = s.get(Ambulance, t.ambulance_id) if t.ambulance_id else None
        if (not amb or trip.ambulance_id != amb.id or amb.status != "reserved" or amb.hospital_id != t.origin
                or (t.needs_advanced and not amb.advanced) or (t.needs_vent and not amb.vent_capable)
                or (t.needs_isolation and not amb.isolation_capable)):
            out.append("Assigned ambulance is no longer reserved or compatible")
    for task in s.execute(select(TransferTask).where(TransferTask.transfer_id == t.id, TransferTask.status == "open",
                                                     TransferTask.mandatory.is_(True)).order_by(TransferTask.id)).scalars():
        out.append(f"Open task ({task.role.replace('_', ' ')}): {task.title}")
    destination = s.get(Hospital, t.destination)
    if not destination or not destination.active:
        out.append("Receiving hospital is inactive")
    bed = s.get(Bed, t.bed_id) if t.bed_id else None
    room = s.get(Room, bed.room_id) if bed else None
    d = department(s, t.destination, t.department_kind)
    if (not bed or bed.status != "reserved" or bed.patient_id != t.patient_id or not room
            or room.department_id != d.id or (t.needs_isolation and not room.isolation)):
        out.append("Receiving bed reservation is no longer valid")
    dd = dept_state(s, d)
    if dd["stale"] or dd["occupied"] + dd["reserved"] > dd["staffed"]:
        out.append("Receiving capacity changed; cancel and replan")
    if t.needs_vent and not s.execute(select(Ventilator).where(Ventilator.reserved_transfer_id == t.id,
                                                               Ventilator.status == "operational")).scalar_one_or_none():
        out.append("The reserved ventilator is no longer operational")
    return out


def allowed(s: Session, t: Transfer, u: User) -> list[str]:
    """Next actions this user may take now (the server re-checks every one when it is submitted)."""
    out = []
    if not transfer_visible(s, t, u):
        return out
    trip = None
    for action, (_, perm, states) in PERMS.items():
        if action == "divert":
            continue  # No independently accepted alternate destination in the current workflow.
        if not can(u, perm) or u.hospital_id != _owner(t, action) or t.state not in states:
            continue
        rs = t.review_status
        if action in ("clinical_accept", "request_info") and rs != "pending_review":
            continue
        if action == "provide_info" and rs != "info_requested":
            continue
        if action == "accept" and rs != "clinically_accepted":
            continue
        if action in ("assign_transport", "assign_crew", "return"):
            trip = trip or _trip(s, t)
        if action == "assign_transport" and trip and trip.status == "assigned":
            continue
        if action == "assign_crew" and (not trip or trip.status not in ("assigned", "en_route")):
            continue
        if action == "return" and (t.ambulance_returned or not trip or trip.status != "arrived"):
            continue
        if action in ("divert", "return_to_origin") and t.outcome == "returning_to_origin":
            continue
        out.append(action)
    return out


def waiting_on(s: Session, t: Transfer, names: dict) -> str:
    o, d = names.get(t.origin, t.origin), names.get(t.destination, t.destination)
    if t.state == "requested":
        return {"pending_review": f"Receiving physician at {d}: clinical review",
                "info_requested": f"Sending team at {o}: information requested",
                "clinically_accepted": f"Receiving coordinator or bed manager at {d}: bed confirmation"}.get(t.review_status, "")
    if t.state == "accepted":
        b = departure_blockers(s, t)
        return "Ready to depart" if not b else f"{len(b)} requirement(s) before departure"
    if t.state == "in_transit":
        return f"Transport team; {o if t.outcome == 'returning_to_origin' else d} confirms arrival"
    if t.state == "arrived" and not t.ambulance_returned:
        return f"Dispatcher at {o}: ambulance return"
    return "Closed"


# ------------------------------------------------------------------ state machine
def act(s: Session, u: User, tid: str, action: str, b=None, key: str | None = None) -> Transfer:
    """Apply one action. `b` is the request body (reason, recheck, ambulance_id, crew, destination, kind, text, ...)."""
    g = lambda name, default=None: getattr(b, name, default) if b is not None else default
    reason = (g("reason", "") or "").strip()
    t = s.get(Transfer, tid)
    if not t:
        fail(404, "Transfer not found")
    if action not in PERMS:
        fail(422, "Unknown action")
    extra = [g("destination")] if action == "divert" and g("destination") else []
    lock_hospitals(s, t.origin, t.destination, *[h for h in extra if s.get(Hospital, h)])
    s.refresh(t)
    side, perm, states = PERMS[action]
    owner = _owner(t, action)
    if not can(u, perm) or u.hospital_id != owner:
        fail(403, f"Only authorised staff of the {'receiving' if owner == t.destination else 'sending'} hospital can do this "
                  f"({PERMISSIONS[perm][1].lower()})")
    if not transfer_visible(s, t, u):
        fail(403, "Transfer is outside your assigned care or transport scope")
    if key:  # authorisation must precede replay; bind the key to actor and action
        previous = s.execute(select(TransferEvent).where(TransferEvent.transfer_id == t.id,
                             TransferEvent.idempotency_key == key)).scalar_one_or_none()
        if previous:
            if previous.actor != u.username or previous.kind != action:
                fail(409, "Idempotency key already used for another actor or action")
            return t
    p = s.get(Patient, t.patient_id)
    now = utcnow()
    if t.state == "accepted" and t.reserved_until and aware(t.reserved_until) < now:
        expire(s, t, "system")
        s.commit()  # persist the release before reporting the error
        fail(409, "Reservation expired and was released; request again if still appropriate")
    if t.state not in states:
        fail(409, f"Not possible while the transfer is {t.state.replace('_', ' ')}")
    current = workflow.is_cleared(s, p) and p.cleared_assessment_id == t.assessment_id
    detail: dict = {}
    trip = _trip(s, t)

    if action == "clinical_accept":
        if t.review_status != "pending_review" or not current:
            fail(409, "The request is not awaiting clinical review or the sending clearance is no longer current")
        t.review_status, t.clinical_accepted_by, t.clinical_accepted_at = "clinically_accepted", u.username, now
        detail = {"note": reason} if reason else {}
    elif action == "request_info":
        if t.review_status != "pending_review":
            fail(409, "The request is not awaiting clinical review")
        if len(reason) < 5:
            fail(422, "State what information is needed")
        t.review_status, t.info_request, t.info_response = "info_requested", reason, None
        detail = {"question": reason}
    elif action == "provide_info":
        if t.review_status != "info_requested":
            fail(409, "No information was requested")
        if len(reason) < 5:
            fail(422, "Enter the information")
        t.review_status, t.info_response = "pending_review", reason
        detail = {"answer": reason}
    elif action == "decline":
        if not reason:
            fail(422, "A reason is required")
        t.state, t.reason = "declined", reason
        detail = {"reason": reason}
    elif action == "accept":
        if t.review_status != "clinically_accepted":
            fail(409, "Clinical acceptance by the receiving physician is required before the bed is confirmed")
        if not current:
            fail(409, "Request is no longer eligible (sending clearance is not current)")
        bed = _reserve_at(s, t, p, t.destination)
        t.state, t.operational_confirmed_by = "accepted", u.username
        t.reserved_until = now + timedelta(minutes=setting(s, "reservation_ttl_minutes"))
        _create_tasks(s, t, bed)
        touch(s, t.destination, t.department_kind)
        detail = {"bed": bed.label, "reserved_until": t.reserved_until.isoformat()}
    elif action == "assign_transport":
        if trip and trip.status == "assigned":
            fail(409, "An ambulance is already assigned")
        amb = compatible_ambulances(s, t.origin, t.needs_advanced, t.needs_vent, t.needs_isolation)
        want = g("ambulance_id")
        if want:
            amb = [a for a in amb if a.id == want]
        if not amb:
            fail(409, "No compatible ambulance is available at the sending hospital"
                 + (" (the selected one is not available or not equipped)" if want else "")
                 + "; the bed reservation stays until it expires")
        employee = select_transport_account(s, t, g("crew_staff_id"))
        a = amb[0]
        a.status, t.ambulance_id = "reserved", a.id
        rv = s.get(TransferReview, t.review_id) if t.review_id else None
        crew = (g("crew", "") or "").strip()[:200]
        if trip:  # earlier assignment was aborted: reuse the row
            trip.ambulance_id, trip.crew, trip.status, trip.assigned_by, trip.assigned_at = a.id, crew, "assigned", u.username, now
        else:
            trip = AmbulanceTrip(transfer_id=t.id, ambulance_id=a.id, crew=crew, level=(rv.transport_level if rv and rv.transport_level else
                                ("als" if t.needs_advanced else "bls")), status="assigned", assigned_by=u.username, assigned_at=now,
                                planned_minutes=route_minutes(s, t.origin, t.destination), delay_minutes=0, updates=[])
            s.add(trip)
        bind_transport(s, trip, employee, u)
        detail = {"ambulance": a.call_sign, "reporting_staff_id": employee.staff_id}
    elif action == "assign_crew":
        if not trip or trip.status not in ("assigned", "en_route"):
            fail(409, "An active ambulance assignment is required")
        if len(reason) < 5:
            fail(422, "Record the reason for assigning or changing the reporting employee")
        employee = select_transport_account(s, t, g("crew_staff_id"))
        bind_transport(s, trip, employee, u)
        detail = {"reporting_staff_id": employee.staff_id, "reason": reason[:200]}
    elif action in ("cancel", "clinical_hold"):
        if not reason:
            fail(422, "A reason is required")
        if t.state == "accepted":
            _release_all(s, t)
        t.state, t.reason = "cancelled", ("Clinical hold: " if action == "clinical_hold" else "") + reason
        if action == "clinical_hold":
            p.cleared_assessment_id = None
        detail = {"reason": reason}
    elif action == "clinical_recheck":
        if not g("recheck", False) or not current:
            fail(409, "An accepted transfer and current clinical clearance are required")
        t.recheck_at, t.recheck_by = now, u.username
        detail = {"note": reason} if reason else {}
    elif action == "depart":
        blockers = departure_blockers(s, t)
        if blockers:
            fail(409, "Departure blocked: " + "; ".join(blockers))
        if p.status == "admitted":
            # Shared discharge/transfer release path always requires cleaning before reuse.
            workflow._release(s, p, "transfer_out")
            touch(s, t.origin, p.department_kind)
        elif p.status != "waiting":
            fail(409, "Invalid patient state")
        else:
            from .ed_encounters import close
            close(s,p,u.username,"transfer")
        from .clinical import on_left
        on_left(s, p, u.username, "transfer_out")
        p.status = "in_transit"
        s.get(Ambulance, t.ambulance_id).status = "transit"
        trip.status, trip.departed_at = "en_route", now
        t.state, t.departed_at, t.reserved_until = "in_transit", now, None  # reservation is protected while in transit
        detail = {"ambulance": t.ambulance_id}
    elif action == "transit_update":
        kind = g("kind", "note")
        if kind not in ("delay", "incident", "deterioration", "note"):
            fail(422, "Unknown update type")
        text_ = (g("text", "") or reason).strip()
        if len(text_) < 3:
            fail(422, "Describe the update")
        delay = int(g("delay_minutes", 0) or 0)
        if delay < 0 or delay > 600:
            fail(422, "Delay must be 0–600 minutes")
        trip.delay_minutes += delay
        trip.updates = [*(trip.updates or []), {"at": now.isoformat(), "by": u.username, "kind": kind, "text": text_[:300],
                                                 "delay_minutes": delay, "severity": "critical" if kind == "deterioration" else
                                                 "warning" if kind in ("delay", "incident") else "info"}]
        detail = {"kind": kind, "text": text_[:300], "delay_minutes": delay}
    elif action == "swap_ambulance":
        if not reason:
            fail(422, "A reason is required")
        old = s.get(Ambulance, t.ambulance_id)
        amb = [a for a in compatible_ambulances(s, t.origin, t.needs_advanced, t.needs_vent, t.needs_isolation) if a.id != old.id]
        if not amb:
            fail(409, "No other compatible ambulance is available")
        old.status, amb[0].status = "out_of_service", "transit"
        t.ambulance_id = trip.ambulance_id = amb[0].id
        trip.updates = [*(trip.updates or []), {"at": now.isoformat(), "by": u.username, "kind": "incident", "severity": "warning",
                                                 "text": f"Ambulance replaced ({old.call_sign} → {amb[0].call_sign}): {reason[:200]}", "delay_minutes": 0}]
        detail = {"from": old.call_sign, "to": amb[0].call_sign, "reason": reason}
    elif action == "divert":
        new = g("destination")
        if not new or new in (t.origin, t.destination) or not s.get(Hospital, new):
            fail(422, "Choose a distinct alternate hospital")
        fail(409, "Automatic diversion unavailable: alternate receiving physician and resource acceptance must be coordinated externally; original reservation unchanged")
    elif action == "return_to_origin":
        if len(reason) < 5:
            fail(422, "A clinical or transport reason is required")
        if t.bed_id:
            s.execute(update(Bed).where(Bed.id == t.bed_id, Bed.status == "reserved").values(status="available", patient_id=None))
        s.execute(update(Ventilator).where(Ventilator.reserved_transfer_id == t.id).values(reserved_transfer_id=None))
        _cancel_tasks(s, t, t.destination)
        t.outcome, t.bed_id = "returning_to_origin", None
        trip.updates = [*(trip.updates or []), {"at": now.isoformat(), "by": u.username, "kind": "incident", "severity": "critical",
                                                 "text": f"Returning to sending hospital: {reason[:200]}", "delay_minutes": 0}]
        touch(s, t.destination, t.department_kind)
        detail = {"reason": reason}
    elif action == "arrive":
        if p.status != "in_transit":
            fail(409, "The patient has not departed")
        if not g("identity_confirmed", False):
            fail(422, "Confirm the patient's identity (two identifiers) against the handover")
        notes = (g("handover_notes", "") or "").strip()
        if len(notes) < 5:
            fail(422, "Record the handover received")
        from .clinical import on_admitted
        if t.outcome == "returning_to_origin":
            d = department(s, t.origin, t.department_kind)
            bed = free_bed(s, d, t.needs_isolation)
            vent = free_ventilator(s, t.origin) if t.needs_vent else None
            if not bed or (t.needs_vent and not vent):
                fail(409, "No free bed (or ventilator) at the sending hospital: the bed manager must make one ready first")
            workflow._occupy(s, p, t.origin, bed, vent, "transfer_return")
            p.status, p.cleared_assessment_id, p.admitted_at = "admitted", None, now
            on_admitted(s, p, u.username)
            s.get(Ambulance, t.ambulance_id).status = "available"
            trip.status, trip.arrived_at, trip.returned_at = "returned", now, now
            t.state, t.outcome, t.ambulance_returned, t.reason = "cancelled", "returned_to_origin", True, "Returned to sending hospital during transport"
            touch(s, t.origin, t.department_kind)
        else:
            bed = s.get(Bed, t.bed_id)
            vent = s.execute(select(Ventilator).where(Ventilator.reserved_transfer_id == t.id)).scalar_one_or_none()
            workflow._occupy(s, p, t.destination, bed, vent, "transfer_in")  # reservation becomes the allocation
            p.hospital_id, p.status, p.cleared_assessment_id, p.admitted_at = t.destination, "admitted", None, now
            on_admitted(s, p, u.username)
            s.get(Ambulance, t.ambulance_id).status = "returning"
            trip.status, trip.arrived_at = "arrived", now
            t.state, t.arrived_at, t.outcome = "arrived", now, t.outcome or "completed"
            touch(s, t.destination, t.department_kind)
        _cancel_tasks(s, t)
        t.identity_confirmed_by, t.handover_notes = u.username, notes[:2000]
        detail = {"handover_notes": notes[:300]}
    elif action == "return":
        a = s.get(Ambulance, t.ambulance_id)
        if t.ambulance_returned or a.status != "returning":
            fail(409, "Ambulance is not awaiting return")
        a.status, t.ambulance_returned = "available", True
        if trip:
            trip.status, trip.returned_at = "returned", now
    t.updated_at = now
    event(s, t, action, u.username, u.hospital_id, detail, key)
    audit(s, u, "transfer_" + action, t.id, reason[:300], hospital_id=u.hospital_id)
    return t


def complete_task(s: Session, u: User, task_id: int, note: str = "") -> TransferTask:
    task = s.get(TransferTask, task_id) or fail(404, "Task not found")
    t = s.get(Transfer, task.transfer_id)
    lock_hospitals(s, t.origin, t.destination)
    s.refresh(task)
    if u.hospital_id != task.hospital_id or u.role != task.role or not can(u, "transfer.task"):
        fail(403, f"This task belongs to the {task.role.replace('_', ' ')} at {task.hospital_id}")
    if not transfer_visible(s, t, u):
        fail(403, "Task is outside your authorized clinical unit or assignment")
    if u.role == "nurse" and task.hospital_id == t.origin:
        from .access_policy import chart_scope
        chart_scope(s, u, s.get(Patient, t.patient_id))
    if task.status != "open" or t.state != "accepted":
        fail(409, "The task is no longer open")
    task.status, task.done_by, task.done_at, task.note = "done", u.username, utcnow(), note.strip()[:300] or None
    event(s, t, "task_done", u.username, u.hospital_id, {"task": task.title})
    audit(s, u, "transfer_task_done", t.id, task.title, hospital_id=u.hospital_id)
    return task


def expire(s: Session, t: Transfer, actor="system"):
    _release_all(s, t)
    t.state, t.reason, t.updated_at = "expired", "Reservation expired before departure", utcnow()
    event(s, t, "expired", actor, None, {})
    audit(s, actor, "transfer_expired", t.id, hospital_id=t.destination)


def bed_ready(s: Session, u: User, bed_id: int):
    bed = s.get(Bed, bed_id) or fail(404, "Bed not found")
    room = s.get(Room, bed.room_id)
    from .tables import Department
    d = s.get(Department, room.department_id)
    if not can(u, "beds.status") or u.hospital_id != d.hospital_id:
        fail(403, "Only this hospital's bed manager or manager can release a bed after cleaning")
    lock_hospitals(s, d.hospital_id)
    s.refresh(bed)
    if bed.status != "out_of_service" or bed.unavailable_reason != "cleaning":
        fail(409, "This bed is not waiting for cleaning")
    bed.status, bed.unavailable_reason = "available", None
    touch(s, d.hospital_id, d.kind)
    audit(s, u, "bed_ready", bed.label, "cleaned", hospital_id=d.hospital_id)
