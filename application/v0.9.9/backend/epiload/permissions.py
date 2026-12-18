"""Central permission registry (Phase 2).

The API checks permissions, not role names. A user's *persona* is derived from the account role and, for nurses and
physicians, the staff position; each persona maps to a permission set defined here. Hospital/patient scope (own hospital,
own unit, assigned patients, the two hospitals of a transfer) is applied in the queries on top of the permission.

Adding a position = adding a persona entry here. `tests/test_permissions.py` calls every protected endpoint as every
demo persona and checks the server's answer against this file; docs/phase2/PERMISSION_MATRIX.md is generated from it."""
from fastapi import Depends
from .security import User, current_user, fail

# ------------------------------------------------------------------ catalogue: permission -> (area, description)
PERMISSIONS: dict[str, tuple[str, str]] = {
    # patients and records
    "patient.list": ("Patients", "List and search the hospital's patients (identity, status, triage level)"),
    "patient.record": ("Patients", "Open a patient's record summary in own hospital"),
    "patient.register": ("Patients", "Register a patient / edit demographics"),
    "patient.chart": ("Patients", "Open the clinical chart"),
    "patient.assess": ("Triage", "Record an assessment (runs Model 1)"),
    "triage.confirm": ("Triage", "Confirm or correct the triage level"),
    "patient.admit": ("Admission", "Admit and allocate a bed"),
    "patient.discharge": ("Admission", "Discharge a patient (releases resources)"),
    "ward.board": ("Inpatient care", "Unit patient board"),
    # bedside care
    "care.vitals": ("Inpatient care", "Record vital signs"),
    "care.mar": ("Inpatient care", "Record medication administration"),
    "care.orders": ("Inpatient care", "Acknowledge orders and results; complete nursing tasks only"),
    "care.io": ("Inpatient care", "Record intake and output"),
    "care.assign_self": ("Inpatient care", "Take an unassigned patient"),
    "care.notes": ("Inpatient care", "Read and write progress notes"),
    "care.messages": ("Inpatient care", "Care-team messages about a patient"),
    "careplan.read": ("Inpatient care", "Read care plans"),
    "careplan.write": ("Inpatient care", "Write and resolve care plans"),
    "order.medication": ("Orders", "Prescribe and stop medicines"),
    "order.clinical": ("Orders", "Order labs, imaging and nursing instructions"),
    "physician.worklist": ("Inpatient care", "Physician worklist"),
    # outpatients
    "outpatient.view": ("Outpatients", "Clinic lists and appointments"),
    "outpatient.update": ("Outpatients", "Check in / mark no-show"),
    "outpatient.consult": ("Outpatients", "Start, complete or refer a consultation"),
    "appointment.book": ("Outpatients", "Book appointments"),
    # nursing management and schedules
    "assignments.view": ("Nursing", "See the unit's patient assignments"),
    "assignments.edit": ("Nursing", "Make patient assignments for the shift"),
    "nursing.overview": ("Nursing", "Unit/hospital nursing overview"),
    "nursing.incidents": ("Nursing", "Incident reports"),
    "schedule.unit": ("Schedules", "Unit roster"),
    "schedule.oncall": ("Schedules", "On-call rota"),
    "schedule.colleagues": ("Schedules", "Colleagues on shift"),
    "schedule.request": ("Schedules", "Submit / cancel own leave and shift requests"),
    "schedule.requests": ("Schedules", "See schedule requests"),
    "education.read": ("Schedules", "Education day calendar"),
    "education.book": ("Schedules", "Reserve an education day"),
    "education.cancel": ("Schedules", "Cancel an education day"),
    "schedule.physicians": ("Schedules", "Physician rota"),
    # transfers
    "transfer.view": ("Transfers", "Transfer center and queues (own hospital; network view without patient identity)"),
    "transfer.handover.view": ("Transfers", "Clinical handover packet of transfers involving own hospital"),
    "transfer.operational_review": ("Transfers", "Capacity review: nominate patients for transfer review"),
    "transfer.review.start": ("Transfers", "Start a transfer eligibility review"),
    "transfer.review.nurse": ("Transfers", "Complete the nurse reassessment step"),
    "transfer.review.decide": ("Transfers", "Physician transfer decision (clinical authorisation)"),
    "transfer.rank": ("Transfers", "See rule-based ranking of receiving hospitals"),
    "transfer.request": ("Transfers", "Send a transfer request"),
    "transfer.clinical_accept": ("Transfers", "Receiving clinical acceptance / request information"),
    "transfer.provide_info": ("Transfers", "Answer the receiving hospital's information request"),
    "transfer.decline": ("Transfers", "Decline an incoming request"),
    "transfer.confirm_bed": ("Transfers", "Confirm the bed (atomic reservation)"),
    "transfer.dispatch": ("Transfers", "Assign/replace ambulance, record ambulance return"),
    "transfer.recheck": ("Transfers", "Predeparture clinical recheck"),
    "transfer.hold": ("Transfers", "Clinical hold"),
    "transfer.cancel": ("Transfers", "Cancel a transfer"),
    "transfer.depart": ("Transfers", "Confirm departure"),
    "transfer.transit_update": ("Transfers", "Report transport updates"),
    "transfer.reroute": ("Transfers", "Divert or return to the sending hospital during transport"),
    "transfer.arrive": ("Transfers", "Confirm arrival, identity and handover"),
    "transfer.task": ("Transfers", "Complete own preparation tasks"),
    # operations
    "beds.board": ("Operations", "Bed board"),
    "beds.status": ("Operations", "Change bed availability / release cleaned beds"),
    "hospital.layout": ("Operations", "Bed-level layout of own hospital"),
    "fleet.status": ("Operations", "Ambulance availability"),
    "resources.manage": ("Operations", "Rooms, staff records, staffing, equipment, capabilities, capacity verification"),
    "alerts.ack": ("Operations", "Acknowledge capacity alerts"),
    "audit.read": ("Governance", "Audit log"),
    "staff.manage.unit": ("Staff", "Manage nursing staff of own unit"),
    "staff.manage.nursing": ("Staff", "Manage nursing staff of the hospital"),
    "staff.manage.hospital": ("Staff", "Manage all staff of the hospital"),
    # administration
    "admin.users": ("Administration", "User accounts"),
    "admin.hospitals": ("Administration", "Hospital registry"),
    "admin.routes.read": ("Administration", "Travel-time table (read)"),
    "admin.routes.write": ("Administration", "Travel-time table (edit)"),
    "admin.settings": ("Administration", "Operational settings"),
    "admin.system": ("Administration", "Model versions, artifact verification, scheduler"),
}

# ------------------------------------------------------------------ personas
_NURSE = {"patient.list", "patient.record", "patient.register", "patient.chart", "patient.assess", "ward.board",
          "care.vitals", "care.mar", "care.orders", "care.io", "care.assign_self", "care.notes", "care.messages", "careplan.read",
          "transfer.view", "transfer.handover.view", "transfer.review.nurse", "transfer.task",
          "schedule.unit", "schedule.oncall", "schedule.colleagues", "schedule.request", "schedule.requests", "education.read",
          "education.book", "education.cancel", "schedule.physicians", "assignments.view", "outpatient.view", "outpatient.update",
          "appointment.book"}
_CHARGE = _NURSE | {"assignments.edit", "nursing.incidents"}
_HEAD = _CHARGE | {"nursing.overview", "staff.manage.unit"}
_DON = _HEAD | {"staff.manage.nursing"}
_PHYSICIAN = {"patient.list", "patient.record", "patient.register", "patient.chart", "patient.assess", "triage.confirm", "patient.admit",
              "patient.discharge", "ward.board", "care.vitals", "care.orders", "care.notes", "care.messages", "careplan.read",
              "careplan.write", "order.medication", "order.clinical", "physician.worklist",
              "transfer.view", "transfer.handover.view", "transfer.operational_review", "transfer.review.start", "transfer.review.decide",
              "transfer.rank", "transfer.clinical_accept", "transfer.provide_info", "transfer.decline", "transfer.recheck", "transfer.hold",
              "transfer.reroute", "transfer.arrive", "transfer.task", "schedule.physicians", "outpatient.view", "outpatient.update",
              "outpatient.consult", "appointment.book"}

PERSONAS: dict[str, dict] = {
    "staff_nurse": {"label": "Staff nurse", "role": "nurse", "workspace": "Nursing — my shift", "perms": _NURSE},
    "charge_nurse": {"label": "Charge nurse", "role": "nurse", "workspace": "Nursing — shift coordination", "perms": _CHARGE},
    "head_nurse": {"label": "Head nurse", "role": "nurse", "workspace": "Nursing management (unit)", "perms": _HEAD},
    "director_of_nursing": {"label": "Director of nursing", "role": "nurse", "workspace": "Nursing management (hospital)", "perms": _DON},
    "resident": {"label": "Resident physician", "role": "clinician", "workspace": "Physician", "perms": _PHYSICIAN},
    "specialist": {"label": "Specialist physician", "role": "clinician", "workspace": "Physician", "perms": _PHYSICIAN},
    "consultant": {"label": "Consultant physician", "role": "clinician", "workspace": "Physician", "perms": _PHYSICIAN},
    "coordinator": {"label": "Transfer coordinator", "role": "coordinator", "workspace": "Transfer center", "perms": {
        "patient.list", "patient.record", "transfer.view", "transfer.handover.view", "transfer.operational_review", "transfer.review.start",
        "transfer.rank", "transfer.request", "transfer.provide_info", "transfer.decline", "transfer.confirm_bed", "transfer.dispatch",
        "transfer.cancel", "transfer.depart", "transfer.reroute", "transfer.arrive", "alerts.ack", "beds.board", "hospital.layout"}},
    "manager": {"label": "Hospital manager", "role": "manager", "workspace": "Hospital management", "perms": {
        "patient.list", "patient.record", "transfer.view", "transfer.operational_review", "transfer.review.start", "alerts.ack", "audit.read",
        "resources.manage", "beds.board", "beds.status", "hospital.layout", "fleet.status", "schedule.unit", "schedule.oncall",
        "education.read", "schedule.physicians", "staff.manage.hospital"}},
    "bed_manager": {"label": "Bed manager", "role": "bed_manager", "workspace": "Bed board", "perms": {
        "transfer.view", "transfer.decline", "transfer.confirm_bed", "transfer.arrive", "transfer.task", "beds.board", "beds.status", "hospital.layout"}},
    "resource_officer": {"label": "Resource officer", "role": "resource_officer", "workspace": "Transfer tasks", "perms": {
        "transfer.view", "transfer.task", "beds.board", "hospital.layout"}},
    "dispatcher": {"label": "Ambulance dispatcher", "role": "dispatcher", "workspace": "Dispatch", "perms": {
        "transfer.view", "transfer.dispatch", "transfer.depart", "transfer.transit_update", "fleet.status"}},
    "transport": {"label": "Ambulance crew / transport medical team", "role": "transport", "workspace": "My transports", "perms": {
        "transfer.view", "transfer.handover.view", "transfer.depart", "transfer.transit_update"}},
    "regional": {"label": "Regional coordinator", "role": "regional", "workspace": "Regional command", "perms": {
        "transfer.view", "alerts.ack", "audit.read", "admin.routes.read"}},
    "admin": {"label": "System administrator", "role": "admin", "workspace": "Administration", "perms": {
        "admin.users", "admin.hospitals", "admin.routes.read", "admin.routes.write", "admin.settings", "admin.system", "audit.read",
        "alerts.ack", "transfer.view", "resources.manage", "beds.status", "fleet.status", "hospital.layout", "schedule.unit",
        "schedule.requests", "education.cancel", "schedule.physicians", "nursing.overview", "nursing.incidents"}},
    # Defined for the next phases (no accounts or screens yet): kept here so the matrix is complete and reviewed up front.
    "receptionist": {"label": "Receptionist", "role": "receptionist", "workspace": "Reception (Phase 4)", "planned": True, "perms": {
        "patient.list", "patient.register", "outpatient.view", "outpatient.update", "appointment.book"}},
    "triage_nurse": {"label": "Emergency triage nurse", "role": "nurse", "workspace": "Emergency triage (Phase 5)", "planned": True,
                     "perms": _NURSE},
    "pharmacist": {"label": "Pharmacist", "role": "pharmacist", "workspace": "Pharmacy (planned)", "planned": True, "perms": {"patient.list"}},
    "lab_technician": {"label": "Laboratory technician", "role": "lab_technician", "workspace": "Laboratory (planned)", "planned": True, "perms": set()},
    "radiology_technician": {"label": "Radiology technician", "role": "radiology_technician", "workspace": "Radiology (planned)", "planned": True, "perms": set()},
    "infection_control": {"label": "Infection control officer", "role": "infection_control", "workspace": "Infection control (planned)", "planned": True,
                          "perms": {"beds.board", "transfer.view"}},
}

_ROLE_DEFAULT = {"nurse": "staff_nurse", "clinician": "specialist"}
for _p in PERSONAS.values():
    unknown = set(_p["perms"]) - set(PERMISSIONS)
    assert not unknown, f"Unknown permissions {unknown}"


def persona(u: User) -> str:
    if u.role in ("nurse", "clinician"):
        pos = u.position if u.position in PERSONAS and PERSONAS[u.position]["role"] == u.role else None
        return pos or _ROLE_DEFAULT[u.role]
    return u.role if u.role in PERSONAS else "unknown"


def perms_for(u: User) -> set[str]:
    p = PERSONAS.get(persona(u))
    return set(p["perms"]) if p else set()


def can(u: User, perm: str) -> bool:
    assert perm in PERMISSIONS, perm
    return perm in perms_for(u)


def need(u: User, *perms: str):
    """Pass if the user has any of the permissions."""
    if not any(can(u, p) for p in perms):
        fail(403, "You do not have permission for this action (" + ", ".join(PERMISSIONS[p][1].lower() for p in perms) + ")")


def allow(*perms: str):
    """FastAPI dependency: authenticated user holding one of the permissions (checked before the request body is used)."""
    for p in perms:
        assert p in PERMISSIONS, p

    def dep(u: User = Depends(current_user)) -> User:
        need(u, *perms)
        return u
    dep.permissions = perms  # introspected by the permission matrix test
    return dep
